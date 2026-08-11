# Custom Wazuh Detection Rules

The custom Wazuh detection rules that mapped CALDERA adversary-emulation activity to MITRE
ATT&CK techniques and generated the "Interesting" alerts in the labelled dataset (`../data/`).
This is `local_rules.xml` as deployed on the Wazuh manager, with only the default Wazuh
boilerplate example rule (rule 100001, the stock `1.1.1.1` sshd-failure demo shipped with every
fresh Wazuh install) removed — everything else is reproduced exactly as run. Supports Section
3.5.1 of the accompanying dissertation.

## File

`local_rules.xml` — 72 custom rules across two rule groups, in the order they appear in the
live file:

| Group | Rule IDs | Coverage |
|---|---|---|
| `caldera,linux,window,macos` | 100174–100208 | 35 rules: authentication (brute-force/successful-login pairs), data collection/staging, C2 (`/dev/tcp`, netcat, suspicious `curl`), log/history tampering, privilege escalation (SUID discovery and exploitation, sudo-from-tmp), across Linux, macOS, and Windows |
| `attack,mitre,caldera` | 100100–100142 | 34 technique-mapped rules (Linux auditd, Windows Sysmon/EventLog, macOS syslog) + 3 behavioural correlation rules (100140–142) that fire when 3+ alerts in the same MITRE category hit the same host within 5 minutes |

Wazuh reserves rule IDs 0–99999 for built-in rules; all custom rules here start at 100000+ per
Wazuh convention. Note the ID gap between 100143–100173 — no rules occupy that range in the
deployed file.

## Deploying

**Via Wazuh dashboard** (recommended — validates XML on save):
1. **Server Management → Rules → Manage rules files → Add new rules file**
2. Paste the contents of `local_rules.xml`, save
3. Restart the manager (**Server Management → Configuration → Restart manager**)

**Via manager filesystem:**
```bash
sudo cp local_rules.xml /var/ossec/etc/rules/
sudo /var/ossec/bin/wazuh-logtest -t   # validate before restarting
sudo systemctl restart wazuh-manager
```

## Rule design notes

**Rule chaining (100194–100197):** rule 100194 matches `sudo` execution from a temp directory
(`decoded_as sudo` + `if_sid 5402,5403` + a `pwd` field match); rules 100195–100197 chain off it
via `<if_sid>100194</if_sid>` to classify *what kind* of sudo-from-tmp activity occurred (SUID
discovery, credential file access, archive staging), rather than duplicating the base match
condition three times.

**Behavioural correlation (100140–142):** these fire on `if_matched_group` against
`caldera_discovery`, `caldera_credentials`, and `caldera_persistence` respectively — 3+ matches
in the same category on the same `agent.name` within a 300-second window.

**Known inconsistency — "defense evasion" group naming is split two ways** in the deployed
file: rules 100109, 100127, 100128, 100129, and 100133 use the group value `caldera_evasion`,
while rules 100180, 100181, 100190, 100191, 100202, and 100203 use `caldera_defense_evasion`.
Both refer to the same conceptual category, but a Wazuh query or dashboard filter on one group
name will not surface alerts tagged with the other. Left as-is here for fidelity to what was
actually deployed and used to generate the dataset; worth normalising to one name if this
ruleset is extended.

**`if_sid` references to built-in rules** (e.g. `5716`, `5715`, `60122`, `60106`, `80700`,
`1002`, `5402`, `5403`) assume the corresponding base Wazuh/auditd/decoder rules are active on
the manager — these are Wazuh's standard IDs for events like SSH auth failure/success, Windows
logon failure/success, and audit log entries, not custom to this ruleset.

## Citation

If reusing these rules, please cite the dissertation:

> Elijah, "Prompt Engineering Strategies for LLM-Based SOC Alert Triage: A Comparative Study for Resource-Constrained SME Environments," MRes dissertation, University of Wolverhampton, 2026.
