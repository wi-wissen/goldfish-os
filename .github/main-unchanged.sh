#!/usr/bin/env bash
# Decides whether a run of build-image.yml may still publish the image it
# built from commit SHA: as :<version> (job build_push) and as :testing (job
# release).
#
#   main-unchanged.sh SHA
#
# Yes (exit 0) if main is still at SHA, or if main moved on only by commits
# that change nothing in the image: every changed file matches the
# "paths-ignore" list of build-image.yml (website, documentation, VM test),
# the same list that keeps such pushes from building. The list is read from
# the workflow file, so the two cannot differ. No (exit 1, with a warning) if
# main has an image change that SHA does not have, for example when an old
# run is started again. Needs GH_TOKEN and GITHUB_REPOSITORY (set in the
# workflow); asks the GitHub API, so no Git history is needed.
set -euo pipefail

sha=$1
workflow="$(dirname "$0")/workflows/build-image.yml"

main_sha=$(gh api "repos/${GITHUB_REPOSITORY}/commits/main" --jq .sha)
if [ "$main_sha" = "$sha" ]; then
    echo "main is still at ${sha}."
    exit 0
fi

# The paths-ignore list of the push trigger: lines "      - "pattern"".
mapfile -t patterns < <(awk '
    /^    paths-ignore:/ { inside = 1; next }
    inside && /^      - / { sub(/^      - /, ""); gsub(/"/, ""); print; next }
    inside { exit }
' "$workflow")
if [ "${#patterns[@]}" -eq 0 ]; then
    echo "::error::No paths-ignore list found in ${workflow}."
    exit 2
fi

# Is the file one of those that build no image? Supports the two forms the
# list uses: "dir/**" (everything below dir) and an exact path.
ignored() { # file
    local pattern
    for pattern in "${patterns[@]}"; do
        case "$pattern" in
            */\*\*) [[ "$1" == "${pattern%\*\*}"* ]] && return 0 ;;
            *\**)
                echo "::error::paths-ignore entry '${pattern}' is not supported by $0 (only dir/** and exact paths)."
                exit 2
                ;;
            *) [ "$1" = "$pattern" ] && return 0 ;;
        esac
    done
    return 1
}

compare="repos/${GITHUB_REPOSITORY}/compare/${sha}...${main_sha}"
status=$(gh api "$compare" --jq .status)
if [ "$status" != ahead ]; then
    echo "::warning::main (${main_sha}) does not contain ${sha} (comparison: ${status})."
    exit 1
fi
# Every file changed since SHA, including the old name of a moved file.
mapfile -t files < <(gh api --paginate "${compare}?per_page=100" \
    --jq '.files[] | .filename, (.previous_filename // empty)')
for file in "${files[@]}"; do
    if ! ignored "$file"; then
        echo "::warning::main moved on to ${main_sha} with a change to ${file}, which is part of the image."
        exit 1
    fi
done
echo "main moved on to ${main_sha}, but only with changes that build no image (${#files[@]} file(s))."
