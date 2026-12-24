# codex-imagegen (vendored)

- Source: https://github.com/Adamdesgns/codex-imagegen, `skills/codex-imagegen/scripts/imagegen.mjs`
- Reviewed revision: `f2727dbc` (MIT, see LICENSE)
- Local changes: `--model` option, recorded in the log; extra Codex features disabled
  (`hooks`, `unified_exec`, `browser_use_external`, `browser_use_full_cdp_access`,
  `skill_mcp_dependency_install`, `multi_agent_v2`), plus `agents.enabled=false`,
  `web_search="disabled"` and `approval_policy="never"`. `code_mode_host` must stay on: Codex
  0.180 only exposes its image tool through it.
- Uses the existing Codex sign-in. The internal image model is not reported by Codex.
