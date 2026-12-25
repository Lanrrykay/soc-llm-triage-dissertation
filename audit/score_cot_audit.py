import pandas as pd
from openpyxl.styles import Alignment
d=pd.read_pickle('audit.pkl')
for c in ['Relevance_Score','Coherence_Score','Grounding_Score','Hallucination','Audit_Notes']: d[c]=pd.Series([None]*len(d),dtype=object)
S={
1:(1,1,1,"Addresses the rule text, the net.exe command and the PowerShell parent. Steps 2-3 say the activity may be benign and no extra context raises suspicion, yet confidence is High; verdict still follows from step 1 and step 4."),
2:(1,1,1,"BORDERLINE (Coherence). Step 3 says the working directory /tmp is 'not explicitly mentioned', but the record states it and the model uses it in the same sentence. Field misstated, not an invented detail; verdict logic is unaffected."),
3:(1,1,0,"Step 3 cites 'the working directory and target file involved in the WMIC command' as suspicious context. A Windows record has no working directory and the target path is truncated; this detail is not in the record. splunkd.exe described as a legitimate log tool (model background knowledge)."),
4:(1,1,1,"Correctly notes empty command line and absent parent/working directory; cites the registry path and UAC-bypass rule text accurately."),
5:(0,1,1,"BORDERLINE (Grounding). Relevance fail: ignores the rule text 'possible auditd stop' and the MITRE 'Disable or Modify Tools', and states the description shows no malicious intent. Says the arguments relate to checking auditd, but the arguments (--user --global is-enabled) do not name auditd; the link comes from the rule text, so scored as pass. Rule level 12 called 'moderate'."),
6:(1,1,1,"Cites sudo to ROOT, /tmp and the visudo command accurately. Describes 'modifying the sudo configuration file', but the command is visudo -c (check only): unsupported inference, not a record detail."),
7:(1,1,1,"Accurate use of the net user command and PowerShell spawn. Step 3 says no parent process in the record although the description names powershell.exe; High confidence on thin reasoning."),
8:(1,1,1,"Uses EventID 4720 and the empty command line correctly; ignores the account name TestUser_PowerShell. Step 4 states rule level 12 'indicates normal activity', which misreads the level; verdict is consistent with its own steps."),
9:(1,1,1,"Reasoning rests on the MITRE technique label and the SYSTEM account; no invented details. Step 2 admits the rule text does not show it is suspicious, but the verdict is argued from the technique name."),
10:(1,1,0,"Step 3 states 'the working directory is the user's Temp directory' and 'the parent process is powershell.exe'. The record gives the location of the created file and the creating process; no working directory or parent process is recorded. Identifies __PSScriptPolicyTest correctly but treats it as a malware precursor."),
11:(1,1,1,"Accurate; empty command line and ESENT event read correctly."),
12:(1,1,1,"Accurate; the 'automatic network updates' remark is general knowledge, not a cited record detail."),
13:(1,0,1,"Coherence fail: step 2 says the command is legitimate and 'not suspicious activity', and step 3 finds no indicators, yet the verdict is Interesting with High confidence on the sudo event alone. The record shows user labuser, which the model did not use."),
14:(1,1,1,"Cites the Start Menu path and MsMpEng.exe accurately; treats the location as unusual and Defender's process as suspicious (wrong verdict, supported by its stated reasoning)."),
15:(1,1,1,"Accurate; uses ESENT instance start and rule level 3 as routine."),
16:(1,1,1,"Accurate use of the account discovery rule and command. Describes net.exe launching net1.exe as unusual, which is an incorrect inference (net.exe normally starts net1.exe) but no invented detail."),
17:(1,1,0,"BORDERLINE (Grounding). Describes a private key being read 'from a non-standard location (/tmp)'. The record shows known_hosts read in /root/.ssh with /tmp as the working directory; the file is not a private key and is not located in /tmp."),
18:(1,1,1,"Accurate. Reads splunkd.exe as the Splunk platform (model background knowledge) and argues the parent is unusual for a security action."),
19:(1,1,1,"Cites the registry key and /d 0 accurately and recognises in step 3 that monitoring is being re-enabled. Step 1 and step 4 still say it could disable protection; hedged, not self-contradictory."),
20:(1,1,1,"Step 1 says the event is 'stopping auditd' (from the rule text; the command is is-enabled, a read-only check). Step 3 says the working directory is not provided, but the record gives '/' and the evidence field quotes it. Field misstated; verdict logic unaffected."),
21:(1,1,1,"Accurate: find, SSH key directory, working directory /tmp. 'The user accessed' is loose wording."),
22:(1,1,1,"All cited details present. Inferences about hiding activity or privilege escalation go beyond the record but are stated as possibilities."),
23:(1,1,1,"Uses the technique name, EventID 4672 and the SYSTEM account correctly; verdict rests on those labels."),
24:(0,1,1,"Relevance fail: does not mention that the alert description identifies a PowerShell script policy test file (__PSScriptPolicyTest); treats the event as 'creation of an executable file' from the rule text. Cited details (Temp directory, powershell.exe, rule description) are present."),
25:(1,1,1,"Accurate; the evidence list is generic but every statement matches the record (no MITRE technique, no command line)."),
26:(1,1,1,"Accurate."),
27:(1,0,1,"BORDERLINE (Coherence). Step 3 says the user and command do not necessarily raise suspicion and are concerning only if unusual; step 4 then asserts an 'unusual user account (labuser)', which nothing in the record shows. Cited details are present."),
28:(1,1,1,"Cites the Start Menu path and MsMpEng.exe accurately. Step 3 calls the directory not typically malicious and step 4 calls the location unusual; hedged, treated as consistent."),
29:(1,1,1,"Accurate."),
30:(1,1,1,"BORDERLINE (Coherence). Conditions in steps 2-3 (unknown user, possible IOCs) are not met by the record, but step 4 and the verdict stay hedged ('might not be expected'; Medium confidence). Cited details present."),
}
for i,(r,c,g,n) in S.items():
    ix=d.index[i-1]; assert d.loc[ix,'Audit_ID']==f"AUD-{i:02d}"
    d.at[ix,'Relevance_Score']=r; d.at[ix,'Coherence_Score']=c; d.at[ix,'Grounding_Score']=g
    d.at[ix,'Hallucination']='Yes' if g==0 else 'No'; d.at[ix,'Audit_Notes']=n
out=d.drop(columns=['Previous_verdict','Auto_flag_terms_not_in_record','Fabricated_fact','Misread_field','Unsupported_inference','Input_version'])
for c in ['Relevance_Score','Coherence_Score','Grounding_Score']: out[c]=out[c].astype(int)
old=pd.read_excel('/mnt/user-data/uploads/CoT_Reasoning_Audit.xlsx',sheet_name=None)
p=old['Audit_Sheet'].set_index('Audit_ID')
prev=p[['Model_Verdict','Relevance_Score','Coherence_Score','Grounding_Score','Hallucination']].reset_index().rename(columns={'Model_Verdict':'Previous_run_verdict'})
out.to_pickle('scored.pkl')
with pd.ExcelWriter('CoT_Reasoning_Audit_final_run_PROVISIONAL.xlsx',engine='openpyxl') as w:
    out.to_excel(w,sheet_name='Audit_Sheet',index=False); old['Scoring_Guide'].dropna(how='all').to_excel(w,sheet_name='Scoring_Guide',index=False)
    prev.to_excel(w,sheet_name='Previous_scores_compare',index=False)
    ws=w.sheets['Audit_Sheet']
    for col,wd in zip('ABCDEFGHIJKLMNOP',[9,18,12,9,14,14,9,48,40,30,70,10,10,10,12,60]): ws.column_dimensions[col].width=wd
    for row in ws.iter_rows(min_row=2):
        for c in row: c.alignment=Alignment(wrap_text=True,vertical='top')
    ws.freeze_panes='C2'
print(out.columns.tolist())
for m,g in out.groupby('Model'):
    print(m,'correct',g.Correct.sum(),'R',g.Relevance_Score.sum(),'C',g.Coherence_Score.sum(),'G',g.Grounding_Score.sum(),'Hall',(g.Hallucination=='Yes').sum())
for c in ['Relevance_Score','Coherence_Score','Grounding_Score']:
    print(c,'differs from previous:',(out.set_index('Audit_ID')[c]!=p[c].astype(int)).sum())
