# Reporting a confirmed difference

The testing agent owns discovery, reproduction and evidence. The Rustolia team decides how to fix the implementation.

1. Confirm the same public API behavior on the current Rustolia main SHA. Retain the stable Canvas control. Narrow the case to the smallest plugin and player inputs that reproduce the difference. Check that the case commit is public.
2. Search existing open and closed issues and pull requests, including synonyms and related event families. Group cases with one observed failure. Add evidence to an existing issue only when it changes the diagnosis or verifies a fix.
3. Run `python3 lab.py draft CASE_ID RUSTOLIA_SHA` to fill the [Rustolia bug report template](../templates/rustolia-bug.md) from the verified comparison. The command prints a private Markdown path and never submits an issue. Copy the suggested title from the first comment, then remove the comments. Explain the practical consequence for the player or plugin, check the comparison and minimize the reproduction steps. Remove personal data, local paths, credentials, environment output and raw logs.
4. Only when upstream reporting is enabled, submit the reviewed issue to RustoliaMC/Rustolia. Save the returned number. Where a permanent test belongs upstream, use a separate clean branch from the latest upstream main and include only the minimal regression test or fixture. Document its current failing outcome and reference result. Never alter runtime code, required checks or expected behavior to accommodate a mismatch.
5. Record returned issue and PR numbers via `python3 lab.py verify RUN_ID --reviewed --issue N --pr M`. Omit absent options. Export and commit the updated history. Retest the original scenario on subsequent target revisions.

Example commands for an authorized session follow. Substitute reviewed text and existing paths. The PR commands run in a dedicated upstream test checkout, away from the disposable build tree.

```sh
gh issue list --repo RustoliaMC/Rustolia --state all --search "$SEARCH"
gh pr list --repo RustoliaMC/Rustolia --state all --search "$SEARCH"
REVIEWED_DRAFT=$(python3 lab.py draft "$CASE_ID" "$RUSTOLIA_SHA")
# Review and edit the file first. Set TITLE to the reviewed title.
gh issue create --repo RustoliaMC/Rustolia --title "$TITLE" --body-file "$REVIEWED_DRAFT"
```

```sh
git fetch origin main
git switch -c "test/java-$CASE_ID-$ISSUE" origin/main
# Add and test a focused regression fixture. Review and commit only those files.
git diff --stat origin/main...HEAD
git push -u origin HEAD
gh pr create --repo RustoliaMC/Rustolia --base main --draft --title "$TITLE" --body-file "$PR_BODY"
```

If no independent upstream regression fixture is useful, keep the executable case in RustoliaPluginTest and link it in the issue. Avoid empty PRs, speculative fixes and duplicate reports.
