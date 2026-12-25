#!/usr/bin/env bash
# Builds a Flutter app for one or more platforms and uploads to the respective store.
#
# Usage (from repo root):
#   ./build_and_upload_release.sh <project-dir> [ios|macos|android] ... [--flavor=<name>] [--dart-define-from-file=<path>] [--skip-upload]
#
# Usage (from within a project directory, e.g. activity-log/mobile):
#   ../../build_and_upload_release.sh [ios|macos|android] ... [--flavor=<name>] [--dart-define-from-file=<path>] [--skip-upload]
#
# Platforms default to "ios android" when none are given. The project
# directory defaults to the current directory.
#
# Credentials: if <project-dir>/release_credentials.sh exists (local,
# gitignored — see release_credentials.sh.example), it's sourced before the
# credential checks below. Multi-tenant projects (pro-iq) export credentials
# themselves before calling this script instead.
#
# --flavor and --dart-define-from-file are both optional and only needed by
# projects with Flutter build flavors (e.g. pro-iq's multi-tenant builds).
# Omitting them preserves today's behavior exactly — no --flavor is passed to
# `flutter build`/`xcodebuild`, and no -scheme override is applied.
#
# --skip-upload builds and archives/exports as usual but skips the store
# upload step, copying the built artifact into build/release_verify/<platform>/
# under the project directory instead. Useful for verifying a release build
# (e.g. checking its code-signed entitlements) before uploading it for real.
#
# Before building, this script auto-bumps the version/build number in
# pubspec.yaml (see bump_pubspec_version.sh) — the build number always
# advances, and the version name (X.Y.Z) is only changed if requested.
#   --version=<X.Y.Z>         Set the version name directly (default: prompts
#                             for a new version name if run from a terminal,
#                             otherwise keeps the current version name).
#   --skip-version-bump      Don't touch pubspec.yaml at all. Used internally
#                             by pro-iq's multi-tenant driver, which bumps
#                             once itself before looping over platforms.
#
# Required env vars (Apple platforms):
#   APPLE_ID                    — Apple ID email (App Store Connect login)
#   APPLE_APP_SPECIFIC_PASSWORD — App-specific password from appleid.apple.com
#   APPLE_TEAM_ID               — 10-character Apple Developer Team ID
#
# Optional env vars (Apple platforms; set all three or none):
#   ASC_API_KEY_PATH            — App Store Connect API team key (.p8), Admin
#                                 role (App Manager can't cloud sign)
#   ASC_API_KEY_ID              — that key's ID
#   ASC_API_KEY_ISSUER_ID       — the team's issuer ID
# When set, xcodebuild signs with the key instead of the Apple ID signed in to
# Xcode. The key must belong to APPLE_TEAM_ID.
#
# Required env vars (Android):
#   GOOGLE_PLAY_JSON_KEY  — Path to the Google service-account JSON key file
#   ANDROID_PACKAGE_NAME  — App package name (e.g. ca.proiq.pro_iq). Defaults to
#                           the applicationId in android/app/build.gradle(.kts)
#                           when unset; flavored projects must set it.

set -uo pipefail

# ── Argument parsing ──────────────────────────────────────────────────────────

usage() {
  echo "Usage: $(basename "$0") [project-dir] [ios|macos|android] ... [--flavor=<name>] [--dart-define-from-file=<path>]"
  echo ""
  echo "  Platforms                Any of: ios, macos, android (default: ios android)"
  echo "  project-dir               Path to the Flutter project (default: current directory)"
  echo "  --flavor=<name>           Optional Flutter build flavor / Xcode scheme name"
  echo "  --dart-define-from-file=<path>  Optional dart-define JSON file"
  echo "  --skip-upload             Build/archive/export only; don't upload to the store"
  echo "  --version=<X.Y.Z>         Set the version name directly (default: prompt/keep)"
  echo "  --skip-version-bump       Don't auto-bump pubspec.yaml's version/build number"
  echo "  --log-dir=<path>          Where to write per-platform log files and"
  echo "                            results.tsv (default: <project-dir>/build/release_logs/<timestamp>)"
  echo ""
  echo "Required env vars (Apple): APPLE_ID, APPLE_APP_SPECIFIC_PASSWORD, APPLE_TEAM_ID"
  echo "Required env vars (Android): GOOGLE_PLAY_JSON_KEY, ANDROID_PACKAGE_NAME"
  exit 1
}

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  usage
fi

PLATFORMS=()
PROJECT_DIR=""
FLAVOR=""
DART_DEFINE_FILE=""
SKIP_UPLOAD=false
SKIP_VERSION_BUMP=false
NEW_VERSION_NAME=""
LOG_DIR=""

for arg in "$@"; do
  if [[ "$arg" == "ios" || "$arg" == "macos" || "$arg" == "android" ]]; then
    PLATFORMS+=("$arg")
  elif [[ "$arg" == --flavor=* ]]; then
    FLAVOR="${arg#*=}"
  elif [[ "$arg" == --dart-define-from-file=* ]]; then
    DART_DEFINE_FILE="${arg#*=}"
  elif [[ "$arg" == "--skip-upload" ]]; then
    SKIP_UPLOAD=true
  elif [[ "$arg" == "--skip-version-bump" ]]; then
    SKIP_VERSION_BUMP=true
  elif [[ "$arg" == --version=* ]]; then
    NEW_VERSION_NAME="${arg#*=}"
  elif [[ "$arg" == --log-dir=* ]]; then
    LOG_DIR="${arg#*=}"
  else
    if [[ -n "$PROJECT_DIR" ]]; then
      echo "Error: unexpected argument '$arg'" >&2
      usage
    fi
    PROJECT_DIR="$arg"
  fi
done

if [[ ${#PLATFORMS[@]} -eq 0 ]]; then
  PLATFORMS=(ios android)
fi

PROJECT_DIR="${PROJECT_DIR:-$PWD}"
PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd)"

# ── Credential checks ─────────────────────────────────────────────────────────

# Single-tenant projects keep their Apple/Google Play secrets in this local,
# gitignored file. Projects that don't have one (pro-iq's driver exports
# credentials per tenant instead) just skip this.
credentials_file="$PROJECT_DIR/release_credentials.sh"
if [[ -f "$credentials_file" ]]; then
  # shellcheck source=/dev/null
  source "$credentials_file"
fi

missing_vars=()

needs_apple=false
needs_android=false
for p in "${PLATFORMS[@]}"; do
  [[ "$p" == "ios" || "$p" == "macos" ]] && needs_apple=true
  [[ "$p" == "android" ]]                && needs_android=true
done

if [[ "$needs_apple" == "true" ]]; then
  # APPLE_TEAM_ID is needed for code signing even when only building, but the
  # ID/password pair is only needed to actually upload via altool.
  [[ -z "${APPLE_TEAM_ID:-}" ]] && missing_vars+=("APPLE_TEAM_ID")
  if [[ "$SKIP_UPLOAD" != "true" ]]; then
    [[ -z "${APPLE_ID:-}" ]]                    && missing_vars+=("APPLE_ID")
    [[ -z "${APPLE_APP_SPECIFIC_PASSWORD:-}" ]] && missing_vars+=("APPLE_APP_SPECIFIC_PASSWORD")
  fi
fi

# Unflavored projects have a single applicationId in their app-level gradle
# file (Groovy `applicationId "x"` or Kotlin `applicationId = "x"`), so no
# per-project wrapper needs to export it. Flavored projects (pro-iq) set
# ANDROID_PACKAGE_NAME themselves per tenant before calling this script.
if [[ "$needs_android" == "true" && -z "${ANDROID_PACKAGE_NAME:-}" ]]; then
  for gradle_file in "$PROJECT_DIR/android/app/build.gradle" "$PROJECT_DIR/android/app/build.gradle.kts"; do
    if [[ -f "$gradle_file" ]]; then
      ANDROID_PACKAGE_NAME="$(grep -E '^[[:space:]]*applicationId' "$gradle_file" \
        | head -1 | sed -E "s/.*[\"']([^\"']+)[\"'].*/\1/")"
      [[ -n "$ANDROID_PACKAGE_NAME" ]] && break
    fi
  done
  export ANDROID_PACKAGE_NAME
fi

if [[ "$needs_android" == "true" && "$SKIP_UPLOAD" != "true" ]]; then
  [[ -z "${GOOGLE_PLAY_JSON_KEY:-}" ]]  && missing_vars+=("GOOGLE_PLAY_JSON_KEY")
  [[ -z "${ANDROID_PACKAGE_NAME:-}" ]]  && missing_vars+=("ANDROID_PACKAGE_NAME")
fi

# Empty unless an API key is configured, which leaves xcodebuild using the
# Apple ID signed in to Xcode. Expand with ${XCODE_AUTH_ARGS[@]+...}: macOS's
# bash 3.2 treats an empty array as unbound under `set -u`.
XCODE_AUTH_ARGS=()
if [[ "$needs_apple" == "true" && -n "${ASC_API_KEY_PATH:-}${ASC_API_KEY_ID:-}${ASC_API_KEY_ISSUER_ID:-}" ]]; then
  [[ -z "${ASC_API_KEY_PATH:-}" ]]      && missing_vars+=("ASC_API_KEY_PATH")
  [[ -z "${ASC_API_KEY_ID:-}" ]]        && missing_vars+=("ASC_API_KEY_ID")
  [[ -z "${ASC_API_KEY_ISSUER_ID:-}" ]] && missing_vars+=("ASC_API_KEY_ISSUER_ID")
  if [[ -n "${ASC_API_KEY_PATH:-}" && ! -f "$ASC_API_KEY_PATH" ]]; then
    echo "Error: ASC_API_KEY_PATH is not a file: $ASC_API_KEY_PATH" >&2
    exit 1
  fi
  XCODE_AUTH_ARGS=(
    -authenticationKeyPath "${ASC_API_KEY_PATH:-}"
    -authenticationKeyID "${ASC_API_KEY_ID:-}"
    -authenticationKeyIssuerID "${ASC_API_KEY_ISSUER_ID:-}"
  )
fi

if [[ ${#missing_vars[@]} -gt 0 ]]; then
  echo "Error: missing required env vars: ${missing_vars[*]}" >&2
  echo "Set them in $credentials_file (copy release_credentials.sh.example and fill in real values)." >&2
  echo "" >&2
  if [[ "$needs_apple" == "true" ]]; then
    echo "  APPLE_ID              — your Apple ID email" >&2
    echo "  APPLE_APP_SPECIFIC_PASSWORD — generate at appleid.apple.com → Sign-In and Security → App-Specific Passwords" >&2
    echo "  APPLE_TEAM_ID               — 10-character Apple Developer Team ID" >&2
  fi
  if [[ "$needs_android" == "true" ]]; then
    echo "  GOOGLE_PLAY_JSON_KEY  — path to Google service-account JSON key file" >&2
    echo "  ANDROID_PACKAGE_NAME  — app package name (e.g. ca.proiq.pro_iq)" >&2
  fi
  exit 1
fi

# ── Project metadata ──────────────────────────────────────────────────────────

PUBSPEC="$PROJECT_DIR/pubspec.yaml"
if [[ ! -f "$PUBSPEC" ]]; then
  echo "Error: pubspec.yaml not found in $PROJECT_DIR" >&2
  exit 1
fi

if [[ "$SKIP_VERSION_BUMP" != "true" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  "$SCRIPT_DIR/bump_pubspec_version.sh" "$PROJECT_DIR" ${NEW_VERSION_NAME:+--version="$NEW_VERSION_NAME"} || {
    echo "Error: version bump failed" >&2
    exit 1
  }
fi

APP_NAME=$(grep '^name:' "$PUBSPEC" | head -1 | awk '{print $2}')
APP_VERSION=$(grep '^version:' "$PUBSPEC" | head -1 | awk '{print $2}')

# ── Logging (console only sees progress dots + the final table) ─────────────
#
# Everything else — flutter/xcodebuild/gradle output, the google play upload
# helper, etc. — is redirected to per-platform log files so a long build
# doesn't scroll a VS Code terminal's scrollback out from under you.

LOG_DIR="${LOG_DIR:-$PROJECT_DIR/build/release_logs/$(date +%Y%m%d_%H%M%S)}"
mkdir -p "$LOG_DIR"
MAIN_LOG="$LOG_DIR/main.log"

(
  echo "Project  : $PROJECT_DIR"
  echo "App      : $APP_NAME $APP_VERSION"
  echo "Platforms: ${PLATFORMS[*]}"
  echo ""
  echo "==> flutter pub get"
  cd "$PROJECT_DIR" && flutter pub get
) > "$MAIN_LOG" 2>&1
pub_get_status=$?

echo "App: $APP_NAME $APP_VERSION"
echo "Log directory: $LOG_DIR"

if [[ $pub_get_status -ne 0 ]]; then
  echo "Error: flutter pub get failed — see $MAIN_LOG" >&2
  exit 1
fi

# ── Temp directory (cleaned up on exit) ──────────────────────────────────────

TMPDIR_WORK="$(mktemp -d)"
trap 'rm -rf "$TMPDIR_WORK"' EXIT

# ── Helper: generate ExportOptions.plist ─────────────────────────────────────

generate_export_options() {
  local dest="$1"
  cat > "$dest" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>method</key>
  <string>app-store-connect</string>
  <key>teamID</key>
  <string>${APPLE_TEAM_ID}</string>
  <key>signingStyle</key>
  <string>automatic</string>
  <key>signingCertificate</key>
  <string>Apple Distribution</string>
  <key>uploadBitcode</key>
  <false/>
  <key>uploadSymbols</key>
  <true/>
</dict>
</plist>
PLIST
}

# ── Helper: call the Google Play API, logging Google's error on failure ─────
#
# Prints the response body on success. On an HTTP error, prints curl's
# error and Google's response body to stderr (the platform log), then
# returns curl's exit code. `curl -sf` used to discard both, leaving a log
# that stopped at the step line with no reason.

play_api_curl() {
  local response rc=0
  response=$(curl -sS --fail-with-body "$@") || rc=$?
  if [ "$rc" -eq 0 ]; then
    printf '%s' "$response"
    return 0
  fi
  echo "    Google Play API call failed (curl exit $rc). Response:" >&2
  printf '%s\n' "${response:-<empty>}" | sed 's/^/    /' >&2
  return "$rc"
}

# ── Helper: upload AAB to Google Play via Publishing API ─────────────────────
#
# Flow:
#   1. Mint a short-lived OAuth2 token from the service-account JSON key (RS256 JWT)
#   2. Create a new edit
#   3. Upload the AAB into that edit
#   4. Assign the build to the internal track (status=completed)
#   5. Commit the edit

google_play_upload() {
  local aab_path="$1"
  local pkg="${ANDROID_PACKAGE_NAME}"
  local key_file="${GOOGLE_PLAY_JSON_KEY}"
  local base_url="https://androidpublisher.googleapis.com/androidpublisher/v3/applications"

  echo "==> [android] Obtaining Google Play OAuth2 token"

  local client_email token_uri private_key now header payload signing_input signature jwt token_response
  client_email=$(python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(d['client_email'])" "$key_file") || return 1
  token_uri=$(python3    -c "import json,sys; d=json.load(open(sys.argv[1])); print(d['token_uri'])"    "$key_file") || return 1
  private_key=$(python3  -c "import json,sys; d=json.load(open(sys.argv[1])); print(d['private_key'])"  "$key_file") || return 1

  now=$(date +%s)
  header=$(printf '{"alg":"RS256","typ":"JWT"}' \
    | openssl base64 -e -A | tr '+/' '-_' | tr -d '=')
  payload=$(printf '{"iss":"%s","scope":"https://www.googleapis.com/auth/androidpublisher","aud":"%s","iat":%s,"exp":%s}' \
    "$client_email" "$token_uri" "$now" "$((now + 3600))" \
    | openssl base64 -e -A | tr '+/' '-_' | tr -d '=')
  signing_input="${header}.${payload}"
  signature=$(printf '%s' "$signing_input" \
    | openssl dgst -sha256 -sign <(printf '%s' "$private_key") \
    | openssl base64 -e -A | tr '+/' '-_' | tr -d '=') || return 1
  jwt="${signing_input}.${signature}"

  local token
  token_response=$(play_api_curl -X POST "$token_uri" \
    -H "Content-Type: application/x-www-form-urlencoded" \
    --data-urlencode "grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer" \
    --data-urlencode "assertion=$jwt") || return 1
  token=$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['access_token'])" "$token_response") || return 1

  echo "==> [android] Creating edit"
  local edit_response
  edit_response=$(play_api_curl -X POST \
    -H "Authorization: Bearer $token" \
    -H "Content-Type: application/json" \
    "${base_url}/${pkg}/edits") || return 1
  local edit_id
  edit_id=$(python3 -c "import sys,json; print(json.loads(sys.argv[1])['id'])" "$edit_response") || return 1
  echo "    edit id: $edit_id"

  echo "==> [android] Uploading AAB"
  local upload_url="https://androidpublisher.googleapis.com/upload/androidpublisher/v3/applications/${pkg}/edits/${edit_id}/bundles?uploadType=media"
  play_api_curl -X POST \
    -H "Authorization: Bearer $token" \
    -H "Content-Type: application/octet-stream" \
    --data-binary "@${aab_path}" \
    "$upload_url" > /dev/null || return 1

  echo "==> [android] Assigning to internal track"
  local track_body
  track_body=$(python3 -c "
import json, sys
version_code = int(sys.argv[1].split('+')[1]) if '+' in sys.argv[1] else 1
print(json.dumps({
    'releases': [{'status': 'completed', 'versionCodes': [str(version_code)]}]
}))
" "$APP_VERSION")
  play_api_curl -X PUT \
    -H "Authorization: Bearer $token" \
    -H "Content-Type: application/json" \
    -d "$track_body" \
    "${base_url}/${pkg}/edits/${edit_id}/tracks/internal" > /dev/null || return 1

  echo "==> [android] Committing edit"
  play_api_curl -X POST \
    -H "Authorization: Bearer $token" \
    "${base_url}/${pkg}/edits/${edit_id}:commit" > /dev/null || return 1
}

# ── Helper: upload an archive's dSYMs to Crashlytics ─────────────────────────
#
# The FlutterFire "upload-crashlytics-symbols" Xcode build phase only starts
# the upload as a background process ("Symbol uploading will proceed in the
# background"). When `flutter build ipa` / `xcodebuild archive` exits, that
# process can be cut off before it finishes, leaving the release's dSYMs
# "Missing (required)" in Crashlytics with no error anywhere (Anglers' Log
# 2.8.4 and Activity Log 2.0.5 both shipped this way). This uploads them
# again synchronously from the archive; Crashlytics dedupes by UUID, so a
# successful build-phase upload is harmless to repeat.
#
# Uses the GoogleService-Info.plist inside the archived app, i.e. the one
# that actually shipped, so flavored builds (pro-iq tenants) pick up the
# right Firebase project. Failure is reported as a warning, not a release
# failure: the build itself is fine, and the symbols can be re-uploaded
# from the archive later.

upload_crashlytics_symbols() {
  local platform="$1"
  local archive_path="$2"
  local warning_file="$3"

  local upload_script
  upload_script=$(find "$PROJECT_DIR/build/$platform/SourcePackages" \
    -type f -path "*firebase-ios-sdk/Crashlytics/upload-symbols" \
    -print -quit 2>/dev/null)
  if [[ -z "$upload_script" ]]; then
    echo "Crashlytics upload-symbols not found" > "$warning_file"
    return 1
  fi

  local gsp_path
  gsp_path=$(find "$archive_path/Products/Applications" \
    -name "GoogleService-Info.plist" -print -quit 2>/dev/null)
  if [[ -z "$gsp_path" ]]; then
    echo "no GoogleService-Info.plist in archive" > "$warning_file"
    return 1
  fi

  echo "==> [$platform] Crashlytics upload-symbols"
  "$upload_script" -gsp "$gsp_path" -p "$platform" "$archive_path/dSYMs" || {
    echo "Crashlytics dSYM upload failed" > "$warning_file"
    return 1
  }
}

# ── Helper: build + upload one platform; echoes result to a status file ───────

build_and_upload() {
  local platform="$1"
  local status_file="$2"
  local work_dir="$TMPDIR_WORK/$platform"
  mkdir -p "$work_dir"

  cd "$PROJECT_DIR"

  if [[ "$platform" == "ios" ]]; then
    local export_options="$work_dir/ExportOptions.plist"
    generate_export_options "$export_options"

    # build/ios/ was already cleared before the parallel builds started — see
    # "Clear stale iOS build output" below.

    # `flutter build ipa` clones Swift packages into build/ios/SourcePackages,
    # but the FlutterFire "upload-crashlytics-symbols" build phase only looks
    # for firebase-ios-sdk/Crashlytics/run under the workspace's DerivedData
    # SourcePackages/checkouts. If DerivedData was cleaned (or Xcode never
    # opened the project), that checkout doesn't exist and the archive fails.
    # Resolving packages here populates DerivedData so the script is found.
    # --config-only first ensures ios/Flutter/ephemeral/Packages exists, which
    # the package graph references.
    echo "==> [$platform] flutter build ios --config-only"
    flutter build ios --release --config-only \
      ${FLAVOR:+--flavor "$FLAVOR"} \
      ${DART_DEFINE_FILE:+--dart-define-from-file "$DART_DEFINE_FILE"} || {
      echo "flutter build ios --config-only failed" > "$status_file"; return 1
    }

    echo "==> [$platform] xcodebuild -resolvePackageDependencies"
    xcodebuild -resolvePackageDependencies \
      -workspace "ios/Runner.xcworkspace" \
      -scheme "${FLAVOR:-Runner}" || {
      echo "xcodebuild -resolvePackageDependencies failed" > "$status_file"
      return 1
    }

    echo "==> [$platform] flutter build ipa"
    flutter build ipa --export-options-plist="$export_options" \
      ${FLAVOR:+--flavor "$FLAVOR"} \
      ${DART_DEFINE_FILE:+--dart-define-from-file "$DART_DEFINE_FILE"} || {
      echo "flutter build ipa failed" > "$status_file"; return 1
    }

    # `flutter build ipa` can't pass an API key to xcodebuild, and it exits 0
    # when only its export fails (e.g. Xcode is signed out). With a key
    # configured, discard its export and export the archive with the key.
    if [[ ${#XCODE_AUTH_ARGS[@]} -gt 0 ]]; then
      local ios_archive
      ios_archive=$(find "build/ios/archive" -maxdepth 1 -name "*.xcarchive" \
        -print -quit)
      rm -rf "build/ios/ipa"
      echo "==> [$platform] xcodebuild -exportArchive (API key)"
      xcodebuild -exportArchive \
        -archivePath "$ios_archive" \
        -exportOptionsPlist "$export_options" \
        -exportPath "build/ios/ipa" \
        -allowProvisioningUpdates \
        "${XCODE_AUTH_ARGS[@]}" || {
        echo "xcodebuild exportArchive failed" > "$status_file"; return 1
      }
    fi

    local ipa_path
    ipa_path=$(find "build/ios/ipa" -name "*.ipa" | head -1)
    if [[ -z "$ipa_path" ]]; then
      echo "no .ipa found in build/ios/ipa/" > "$status_file"; return 1
    fi

    if [[ "$SKIP_UPLOAD" == "true" ]]; then
      local verify_dir="$PROJECT_DIR/build/release_verify/ios"
      mkdir -p "$verify_dir"
      cp "$ipa_path" "$verify_dir/"
      echo "==> [$platform] skipped upload (--skip-upload); copied to $verify_dir"
      echo "ok" > "$status_file"
      return 0
    fi

    # build/ios/ is cleared before every run, so this is the only archive.
    local archive_path
    archive_path=$(find "build/ios/archive" -maxdepth 1 -name "*.xcarchive" \
      -print -quit)
    upload_crashlytics_symbols "$platform" "$PROJECT_DIR/$archive_path" \
      "$status_file.warning"

    echo "==> [$platform] xcrun altool --upload-app"
    xcrun altool --upload-app \
      --file "$ipa_path" \
      --type ios \
      --username "$APPLE_ID" \
      --password "$APPLE_APP_SPECIFIC_PASSWORD" \
      --verbose || {
      echo "altool upload failed" > "$status_file"; return 1
    }

  elif [[ "$platform" == "macos" ]]; then
    # xcodebuild resolves the Swift Package graph before running any Xcode
    # build phases, so macos/Flutter/ephemeral/Packages/FlutterGeneratedPluginSwiftPackage
    # must already exist on disk with a correct MACOSX_DEPLOYMENT_TARGET
    # before `xcodebuild archive` runs — otherwise it fails outright ("cannot
    # be accessed") or, worse, silently keeps its default (too-low) platform
    # floor. --config-only regenerates the Xcode project config/ephemeral
    # files without doing a full build.
    echo "==> [$platform] flutter build macos --config-only"
    flutter build macos --release --config-only \
      ${FLAVOR:+--flavor "$FLAVOR"} \
      ${DART_DEFINE_FILE:+--dart-define-from-file "$DART_DEFINE_FILE"} || {
      echo "flutter build macos --config-only failed" > "$status_file"; return 1
    }

    local archive_path="$work_dir/${APP_NAME}.xcarchive"

    # Flavored macOS builds use a per-flavor Xcode configuration named
    # "Release-<Flavor>" with its first letter capitalized (e.g. flavor
    # "proIq" -> configuration "Release-ProIq") — this is where TENANT_ID
    # and other per-tenant xcconfig values come from. Without this, the
    # archive silently falls back to the generic "Release" configuration,
    # which has no TENANT_ID set.
    # Note: ${FLAVOR^} (bash 4+) isn't used here because /usr/bin/env bash
    # resolves to macOS's stock bash 3.2 on this machine.
    local xcode_configuration="Release"
    if [[ -n "$FLAVOR" ]]; then
      local flavor_titlecase
      flavor_titlecase="$(tr '[:lower:]' '[:upper:]' <<< "${FLAVOR:0:1}")${FLAVOR:1}"
      xcode_configuration="Release-${flavor_titlecase}"
    fi

    # `clean` guards against xcodebuild reusing stale product/signing
    # artifacts from a previous local build (e.g. a plain `flutter run` or
    # `flutter build`) sitting in the shared build/macos/Build/Products/
    # directory — Flutter pins SYMROOT there instead of per-run DerivedData.
    #
    # -allowProvisioningUpdates lets Xcode fetch/refresh the right profile for
    # this archive instead of silently reusing whatever's cached locally.
    echo "==> [$platform] xcodebuild clean archive"
    xcodebuild clean archive \
      -workspace "macos/Runner.xcworkspace" \
      -scheme "${FLAVOR:-Runner}" \
      -configuration "$xcode_configuration" \
      -archivePath "$archive_path" \
      -allowProvisioningUpdates \
      ${XCODE_AUTH_ARGS[@]+"${XCODE_AUTH_ARGS[@]}"} \
      CODE_SIGN_STYLE=Automatic \
      DEVELOPMENT_TEAM="$APPLE_TEAM_ID" || {
      echo "xcodebuild archive failed" > "$status_file"; return 1
    }

    local export_options="$work_dir/ExportOptions.plist"
    generate_export_options "$export_options"

    local export_path="$work_dir/export"
    echo "==> [$platform] xcodebuild -exportArchive"
    xcodebuild -exportArchive \
      -archivePath "$archive_path" \
      -exportOptionsPlist "$export_options" \
      -exportPath "$export_path" \
      -allowProvisioningUpdates \
      ${XCODE_AUTH_ARGS[@]+"${XCODE_AUTH_ARGS[@]}"} || {
      echo "xcodebuild exportArchive failed" > "$status_file"; return 1
    }

    local pkg_path
    pkg_path=$(find "$export_path" -name "*.pkg" | head -1)
    if [[ -z "$pkg_path" ]]; then
      echo "no .pkg found in export output at $export_path" > "$status_file"; return 1
    fi

    if [[ "$SKIP_UPLOAD" == "true" ]]; then
      local verify_dir="$PROJECT_DIR/build/release_verify/macos"
      mkdir -p "$verify_dir"
      cp -R "$archive_path" "$verify_dir/"
      cp "$pkg_path" "$verify_dir/"
      echo "==> [$platform] skipped upload (--skip-upload); copied to $verify_dir"
      echo "ok" > "$status_file"
      return 0
    fi

    upload_crashlytics_symbols "$platform" "$archive_path" \
      "$status_file.warning"

    echo "==> [$platform] xcrun altool --upload-app"
    xcrun altool --upload-app \
      --file "$pkg_path" \
      --type macos \
      --username "$APPLE_ID" \
      --password "$APPLE_APP_SPECIFIC_PASSWORD" \
      --verbose || {
      echo "altool upload failed" > "$status_file"; return 1
    }

  elif [[ "$platform" == "android" ]]; then
    echo "==> [$platform] flutter build appbundle --release"
    flutter build appbundle --release \
      ${FLAVOR:+--flavor "$FLAVOR"} \
      ${DART_DEFINE_FILE:+--dart-define-from-file "$DART_DEFINE_FILE"} || {
      echo "flutter build appbundle failed" > "$status_file"; return 1
    }

    # A flavor's release AAB lands under a flavor-qualified subdirectory
    # (e.g. build/app/outputs/bundle/proIqRelease/), not the flat
    # .../bundle/release/ path used when no flavor is configured. Search only
    # this build's directory: other flavors' bundles from earlier runs stay on
    # disk, and searching the whole tree can pick another tenant's AAB.
    local aab_dir="build/app/outputs/bundle/release"
    if [[ -n "$FLAVOR" ]]; then
      aab_dir="build/app/outputs/bundle/${FLAVOR}Release"
    fi
    local aab_path
    aab_path=$(find "$aab_dir" -name "*.aab" | head -1)
    if [[ -z "$aab_path" ]]; then
      echo "no .aab found in $aab_dir/" > "$status_file"; return 1
    fi

    if [[ "$SKIP_UPLOAD" == "true" ]]; then
      local verify_dir="$PROJECT_DIR/build/release_verify/android"
      mkdir -p "$verify_dir"
      cp "$aab_path" "$verify_dir/"
      echo "==> [$platform] skipped upload (--skip-upload); copied to $verify_dir"
      echo "ok" > "$status_file"
      return 0
    fi

    google_play_upload "$aab_path" || {
      echo "Google Play upload failed" > "$status_file"; return 1
    }
  fi

  echo "ok" > "$status_file"
}

# ── Clear stale iOS build output ─────────────────────────────────────────────
#
# Guards against the iOS archive step reusing a stale build/ios/ product from
# a previous local `flutter run`/`flutter build` — without it, Xcode's
# incremental build can skip reprocessing Info.plist and ship the OLD
# CFBundleVersion even though pubspec.yaml was just bumped, which App Store
# Connect then rejects as a duplicate version. Same class of staleness
# already guarded against for macOS via `xcodebuild clean archive`.
#
# Scoped to build/ios/ only (not `flutter clean`, which wipes the whole
# build/ dir and .dart_tool/) so nothing else is disturbed. It runs here,
# before the parallel builds, rather than inside the iOS build: the other
# platforms' Flutter tooling also writes build/ios/SourcePackages, and a
# concurrent `rm -rf` fails with "Directory not empty".
#
# It's also retried: the version bump edits pubspec.yaml, which makes an open
# IDE (e.g. VS Code's Dart extension) run its own `pub get` in the
# background, and that can repopulate build/ios/SourcePackages mid-delete.

if [[ " ${PLATFORMS[*]} " == *" ios "* ]]; then
  echo "==> rm -rf build/ios" >> "$MAIN_LOG"
  rm_attempt=1
  until rm -rf "$PROJECT_DIR/build/ios" >> "$MAIN_LOG" 2>&1; do
    if [[ $rm_attempt -ge 5 ]]; then
      echo "Error: rm -rf build/ios failed — see $MAIN_LOG" >&2
      exit 1
    fi
    echo "rm -rf build/ios failed (attempt $rm_attempt); retrying" >> "$MAIN_LOG"
    rm_attempt=$((rm_attempt + 1))
    sleep 2
  done
fi

# ── Run every platform in parallel, collecting results ───────────────────────
#
# Each platform runs in its own subshell so `cd "$PROJECT_DIR"` inside
# build_and_upload doesn't race with its siblings, and its entire output is
# redirected to its own log file. `trap - EXIT` clears the inherited
# TMPDIR_WORK cleanup trap inside the subshell — otherwise the first platform
# to finish would delete TMPDIR_WORK (status files, work dirs) out from under
# the platforms still running.

pids=()
for platform in "${PLATFORMS[@]}"; do
  status_file="$TMPDIR_WORK/${platform}.status"
  log_file="$LOG_DIR/${platform}.log"
  (
    trap - EXIT
    build_and_upload "$platform" "$status_file"
  ) > "$log_file" 2>&1 &
  pids+=($!)
done

# Progress indicator: a `.` every few seconds while builds run, since all
# real output is going to the log files above.
(
  trap - EXIT
  while true; do
    sleep 3
    printf '.'
  done
) &
spinner_pid=$!
disown "$spinner_pid" 2>/dev/null

for pid in "${pids[@]}"; do
  wait "$pid"
done

kill "$spinner_pid" 2>/dev/null
wait "$spinner_pid" 2>/dev/null
echo ""

# ── Summary report ────────────────────────────────────────────────────────────

RESULTS_FILE="$LOG_DIR/results.tsv"
: > "$RESULTS_FILE"

echo "────────────────────────────────────────────────────────────────────────────"
echo " Build & Upload Report"
echo "────────────────────────────────────────────────────────────────────────────"

all_ok=true
for platform in "${PLATFORMS[@]}"; do
  status="$(cat "$TMPDIR_WORK/${platform}.status" 2>/dev/null || echo "unknown error")"
  log_file="$LOG_DIR/${platform}.log"
  if [[ "$status" == "ok" ]]; then
    if [[ "$SKIP_UPLOAD" == "true" ]]; then
      result="built"
      echo " $platform: Built ✓ (not uploaded) — log: $log_file"
    else
      result="uploaded"
      echo " $platform: Uploaded ✓ — log: $log_file"
    fi
    warning_file="$TMPDIR_WORK/${platform}.status.warning"
    if [[ -f "$warning_file" ]]; then
      echo "   ⚠ $(cat "$warning_file") — upload the archive's dSYMs manually"
    fi
    printf '%s\t%s\t%s\t%s\n' "$platform" "$result" "-" "$log_file" >> "$RESULTS_FILE"
  else
    echo " $platform: Failed ✗ - $status — log: $log_file"
    printf '%s\t%s\t%s\t%s\n' "$platform" "failed" "$status" "$log_file" >> "$RESULTS_FILE"
    all_ok=false
  fi
done

echo "────────────────────────────────────────────────────────────────────────────"

if [[ "$all_ok" == "true" ]]; then
  echo ""
  echo "$APP_NAME $APP_VERSION uploaded successfully."
  exit 0
else
  exit 1
fi
