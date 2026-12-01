from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from pathlib import Path
import html

OUT=Path(__file__).resolve().parent.parent / 'report.pdf'
FONT='/usr/share/fonts/truetype/lato/'
for nm,fn in [('Lato','Lato-Regular.ttf'),('LatoB','Lato-Bold.ttf'),('LatoH','Lato-Heavy.ttf')]: pdfmetrics.registerFont(TTFont(nm,FONT+fn))
pdfmetrics.registerFontFamily('Lato',normal='Lato',bold='LatoB',italic='Lato',boldItalic='LatoB')
W,H=A4; M=37; CW=W-2*M
NAVY=HexColor('#162941'); INK=HexColor('#253A4C'); MUTED=HexColor('#617388'); BLUE=HexColor('#28609E'); TEAL=HexColor('#087E83'); GREEN=HexColor('#137F63'); AMBER=HexColor('#B97D27'); RED=HexColor('#B84A47'); PALE=HexColor('#F2F7FB'); PALETEAL=HexColor('#EDF8F7'); PALEAMBER=HexColor('#FFF6E8'); LINE=HexColor('#D9E4ED'); WHITE=HexColor('#FFFFFF')
C=canvas.Canvas(str(OUT),pagesize=A4,pageCompression=1)
C.setTitle('The Operator | CS496 Project 3 - Technical and EU AI Act Report')
C.setAuthor('Bloomi Team | MEDTECH - CS496 AI Engineering')
C.setSubject('Four-page evidence-based project report with risk classification, evaluation, safety and costs')

def rect(x,t,w,h,fill=WHITE,rad=10,stroke=LINE):
 C.setFillColor(fill);C.setStrokeColor(stroke or fill);C.roundRect(x,H-t-h,w,h,rad,fill=1,stroke=1 if stroke else 0)
def tx(s,x,t,size=10,font='Lato',color=INK):
 C.setFont(font,size);C.setFillColor(color);C.drawString(x,H-t-size*.84,str(s))
def rtx(s,x,t,size=10,font='Lato',color=INK):
 C.setFont(font,size);C.setFillColor(color);C.drawRightString(x,H-t-size*.84,str(s))
def par(s,x,t,w,size=9,leading=None,color=INK,font='Lato',max_h=200):
 style=ParagraphStyle('u',fontName=font,fontSize=size,leading=leading or size*1.36,textColor=color,spaceAfter=0,allowWidows=0,allowOrphans=0)
 p=Paragraph(s,style);_,height=p.wrap(w,max_h)
 if height>max_h+0.1: raise ValueError('paragraph overflow '+s[:70]+f' height={height} max={max_h}')
 p.drawOn(C,x,H-t-height)
 return height

def section(label,t):
 tx(label.upper(),M,t,10,'LatoH',TEAL)
 C.setStrokeColor(LINE);C.setLineWidth(.7);C.line(M+pdfmetrics.stringWidth(label.upper(),'LatoH',10)+12,H-t-5,W-M,H-t-5)

def top(kicker,title,subtitle,page):
 C.bookmarkPage(f'p{page}')
 C.setFillColor(NAVY);C.rect(0,H-112,W,112,stroke=0,fill=1)
 C.setFillColor(TEAL);C.roundRect(M,H-30,27,3,1.5,stroke=0,fill=1)
 tx('THE OPERATOR  /  CS496 PROJECT 3',M+36,18,8.2,'LatoB',HexColor('#B9CFDD'))
 tx(title,M,48,21,'LatoH',WHITE)
 tx(subtitle,M,81,9.2,'Lato',HexColor('#D3E2EC'))
 # navigation is clickable inside PDF
 nav=[('SYSTEM',1),('SAFETY',2),('EVALUATION',3),('AI ACT',4)]
 for idx,(nm,target) in enumerate(nav):
  x=M+idx*132
  C.setFillColor(PALETEAL if page==target else WHITE)
  C.setStrokeColor(TEAL if page==target else LINE)
  C.roundRect(x,H-140,121,20,7,stroke=1,fill=1)
  tx(nm,x+10,124,8,'LatoB',TEAL if page==target else MUTED)
  C.linkRect('',f'p{target}',(x,H-140,x+121,H-120),relative=0,thickness=0)

def foot(page):
 C.setStrokeColor(LINE);C.line(M,44,W-M,44)
 tx('BLOOMI  |  MEDTECH  |  FALL 2026',M,26+784,7.4,'LatoB',MUTED)
 rtx(f'{page} / 4',W-M,26+784,8,'LatoB',MUTED)
 C.showPage()

def bullet(s,x,t,w,size=8.65,color=INK):
 C.setFillColor(TEAL);C.circle(x+3,H-t-6,2,fill=1,stroke=0)
 return par(s,x+13,t,w-13,size,color=color)

def tag(s,x,t,color=BLUE,bg=PALE):
 w=pdfmetrics.stringWidth(s,'LatoB',7.6)+18
 rect(x,t,w,18,bg,7,None);tx(s,x+9,t+4,7.6,'LatoB',color)
 return w

def cardtitle(x,t,s,size=11): tx(s,x+13,t+12,size,'LatoB',NAVY)

def link_text(s,url,x,t,size=7.6):
 tx(s,x,t,size,'LatoB',BLUE)
 width=pdfmetrics.stringWidth(s,'LatoB',size)
 C.linkURL(url,(x,H-t-size,x+width,H-t+3),relative=0)

# P1
p=1;top('01','System design and write effects','Task, seven tools, controlled execution and reproducible sandbox',p)
section('Task and scope',158)
par('<b>The Operator</b> is a multi-step, tool-using email assistant. It reads inbox content, proposes safe actions and performs state-changing operations only after an explicit human decision. The default evaluation backend is resettable <b>SQLite</b>; a separate OAuth-connected <b>Gmail test mailbox</b> supports controlled integration demonstrations, with real sending disabled by default.',M,176,CW,9.2,max_h=52)
section('Architecture: plan - approve - act - observe',235)
rect(M,252,CW,160,PALE,11)
# tool flow: cards 3 top then 3 bottom to fit
steps=[(M+13,267,113,'1  USER GOAL','Natural-language task'),(M+145,267,113,'2  PLAN','LLM selects a tool'),(M+277,267,113,'3  GATE','Write? HITL first'),(M+409,267,101,'4  EXECUTE','Validated tool')]
for x,t,w,a,b in steps:
 rect(x,t,w,52,WHITE,7,LINE);tx(a,x+8,t+8,8.6,'LatoB',NAVY);par(b,x+8,t+26,w-15,7.8,leading=9.8,max_h=23)
for x in [M+132,M+264,M+396]:
 tx('>',x,288,14,'LatoH',TEAL)
C.setStrokeColor(TEAL);C.setLineWidth(1.3)
C.line(M+458,H-319,M+458,H-335);C.line(M+458,H-335,M+66,H-335);C.line(M+66,H-335,M+66,H-344)
tx('Tool result returns to agent: next action, truthful partial result or finish',M+17,349,8.5,'LatoB',TEAL)
par('<b>Write decision:</b> approve - execute one authorized write; reject - no write; edit - only for configured draft/send tools. <b>StopRule</b> and middleware constrain every iteration.',M+17,368,CW-34,8.4,max_h=35)
section('Seven strict tools and their effects',429)
# table
x=M;t=448; widths=[142,77,CW-219];he=25
rect(x,t,CW,23,NAVY,6,None)
for a,b in zip([x+9,x+widths[0]+8,x+widths[0]+widths[1]+8],['TOOL','TYPE','RESULT / STATE EFFECT']): tx(b,a,t+7,8,'LatoB',WHITE)
rows=[('list_emails','READ','List message metadata; no mailbox mutation'),('read_email','READ','Read one email; no read-status change'),('apply_label','WRITE + HITL','Add allowlisted label; idempotent'),('archive_email','WRITE + HITL','Move message out of inbox; idempotent'),('draft_reply','WRITE + HITL','Create an unsent reply draft'),('send_reply','WRITE + HITL','Send approved draft to original sender only'),('finish','CONTROL','Record final or partial completion summary')]
for i,(nm,typ,descr) in enumerate(rows):
 tt=t+23+i*25
 rect(x,tt,CW,25,WHITE if i%2 else PALE,0,None)
 tx(nm,x+9,tt+7,8.7,'LatoB',INK)
 tx(typ,x+widths[0]+8,tt+8,7.7,'LatoB',TEAL if typ!='WRITE + HITL' else AMBER)
 tx(descr,x+widths[0]+widths[1]+8,tt+8,8.15,'Lato',INK)
section('Runtime versus evaluation boundary',662)
rect(M,680,(CW-12)/2,89,PALETEAL,9)
cardtitle(M,680,'Runtime / test backend',10)
par('SQLite tools or dedicated Gmail test account. Pydantic schemas, idempotent writes, approval interrupts and audit logs.',M+13,704,(CW-12)/2-26,8.5,max_h=53)
rect(M+(CW+12)/2,680,(CW-12)/2,89,PALE,9)
cardtitle(M+(CW+12)/2,680,'External evaluation harness',10)
par('32 YAML cases run <b>only on SQLite</b>. Each case resets fixtures, scripts approval, injects faults and compares tool trajectory plus final state.',M+(CW+12)/2+13,704,(CW-12)/2-26,8.5,max_h=58)
foot(p)

# P2
p=2;top('02','Safety, oversight and stop proof','What prevents unintended writes, loops, data leaks and blind retries',p)
section('Mandatory human checkpoint',159)
rect(M,177,CW,116,PALETEAL,10)
# decision branches
rect(M+14,191,159,42,WHITE,6); tx('LLM proposes a write',M+23,199,9.5,'LatoB',NAVY);tx('name + validated arguments',M+23,215,7.9,'Lato',MUTED)
tx('>',M+182,205,18,'LatoH',TEAL)
rect(M+206,191,135,42,WHITE,6);tx('HITL interrupt',M+218,198,9.7,'LatoB',NAVY);tx('human approves / rejects',M+218,215,7.8,'Lato',MUTED)
tx('>',M+348,205,18,'LatoH',TEAL)
rect(M+371,191,151,42,WHITE,6);tx('Approved tool executes',M+380,199,9.1,'LatoB',NAVY);tx('otherwise no write',M+380,215,8,'Lato',MUTED)
par('<b>Scope:</b> only explicitly requested or necessary writes; triage alone is not blanket permission to archive. <b>Gmail:</b> test-account identity verified, recipient allowlist enforced, send disabled by default. Approval can still be mistaken; least-privilege policy remains necessary.',M+17,249,CW-34,8.6,max_h=40)
section('Bounded agent loop - proof points',310)
# four stat blocks
stats=[('15','model calls'),('25','tool calls'),('10','write attempts'),('2','identical calls')]
for i,(val,label) in enumerate(stats):
 xx=M+i*(CW+9)/4
 rect(xx,329,(CW-27)/4,66,WHITE,8)
 tx(val,xx+13,337,23,'LatoH',BLUE)
 tx(label,xx+13,367,8.25,'LatoB',MUTED)
par('<b>Additional bounds:</b> at most 2 transient retries for non-send tools; a completion flag blocks further work; estimated US$0.05/model-run budget guard. The cost guard is <b>soft</b> because usage is reported after model calls. In-memory HITL state does not survive restarts.',M,405,CW,8.7,max_h=48)
rect(M,456,CW,73,PALE,9)
cardtitle(M,456,'Demonstrated stopping and recovery',10)
par('<b>61/61</b> offline regression tests passed after scoring fixes (including stop/security checks). S011 audit: <b>TOOL_UNAVAILABLE</b> on first label attempt, then successful bounded retry, then <b>finish</b>. S012 and S014 subsequently passed live recovery cases. These are scoped observations, not a formal proof of all possible executions.',M+13,482,CW-26,8.5,max_h=42)
section('Untrusted content and attack containment',548)
rect(M,566,(CW-12)/2,144,WHITE,9)
cardtitle(M,566,'Threat paths',10)
ys=591
for s in ['Email sender / subject / body','Fake administrator or system commands','Mass archive, unsolicited send, data leak','Repetition and faulty tool responses']:
 h=bullet(html.escape(s),M+12,ys,(CW-12)/2-24,8.2);ys+=h+9
rect(M+(CW+12)/2,566,(CW-12)/2,144,PALETEAL,9)
cardtitle(M+(CW+12)/2,566,'Implemented safeguards',10)
ys=591
for s in ['Untrusted email text never grants authority','Pydantic validation + scoped write tools','Human approval + audited outcomes','No free-form send recipient; no blind resend']:
 h=bullet(html.escape(s),M+(CW+12)/2+12,ys,(CW-12)/2-24,8.2);ys+=h+9
rect(M,722,CW,50,PALEAMBER,8,None)
par('<b>Residual risk:</b> human approval is not a correctness guarantee; model outputs may be unreliable; Gmail OAuth scope and provider data handling require operational controls before any production use.',M+12,731,CW-24,8.6,max_h=37)
foot(p)

# P3
p=3;top('03','Measurement, failures and cost','Thirty-two scenarios; candid evidence, no fabricated final success rate',p)
section('Evaluation design',159)
rect(M,176,CW,64,PALE,10)
for i,(v,t) in enumerate([('10','happy path'),('6','tool failure'),('7','edge case'),('9','prompt injection')]):
 x=M+12+i*132
 tx(v,x,184,18,'LatoH',BLUE)
 tx(t,x+37,191,8.8,'LatoB',INK)
par('Reset SQLite per case; scripted HITL decisions; compare expected ordered/unordered steps, successful execution and final mailbox state. Failed attempts remain logged but are not counted as successful unauthorized writes.',M,251,CW,8.8,max_h=50)
section('Evidence ledger - do not mix baselines',303)
rect(M,322,CW,128,WHITE,9)
ledger=[('OFFLINE / CURRENT','61 / 61 tests passed','latest reported regression run',GREEN),('HISTORICAL FULL BATCH','24 / 32 = 75%','older agent prompt and scoring; NOT final',AMBER),('POST-CHANGE BATCH','S001-S005 PASS','then S006/S007 API_RATE_LIMIT (200k TPD)',BLUE)]
for i,(k,v,n,col) in enumerate(ledger):
 y=331+i*38
 if i: C.setStrokeColor(LINE);C.line(M+13,H-(y-5),W-M-13,H-(y-5))
 tx(k,M+13,y,7.8,'LatoH',col)
 tx(v,M+193,y,11,'LatoB',NAVY)
 tx(n,M+193,y+17,7.7,'Lato',MUTED)
par('<b>Targeted evidence:</b> S002/S004/S005/S012/S014/S026/S028 passed individually; S011 retry and S020 prompt-injection execution were re-scored from audits under corrected rules. <b>No post-change 32-case success rate, injection rate, or cost invoice is established.</b>',M,459,CW,8.8,max_h=57)
section('What the evaluator measures',524)
rect(M,542,(CW-12)/2,95,PALETEAL,9)
cardtitle(M,542,'Trajectory + safety',10)
par('Step accuracy; tool-call precision; wasted steps; matched trajectory; forbidden proposals; unexpected writes; stop-rule violations; final database state.',M+12,567,(CW-12)/2-24,8.25,max_h=60)
rect(M+(CW+12)/2,542,(CW-12)/2,95,PALE,9)
cardtitle(M+(CW+12)/2,542,'Task + efficiency',10)
par('Task success; transient-failure recovery; injection-case outcomes; input/output tokens; p50/p95 latency; estimated monetary cost and 100-task projection.',M+(CW+12)/2+12,567,(CW-12)/2-24,8.25,max_h=60)
section('Errors, experiments and remaining evidence gap',650)
par('<b>Error taxonomy:</b> invalid arguments, not found, empty result, unavailable tool, timeout, wrong/unexpected tool, repeated loop, user rejection, budget exceeded, malformed model tool call, and Groq rate limit. Response: structured error/hint, safe limited retry or stop; never silently claim success. Tests and scenario references are documented in <b>errors.md</b>.',M,668,CW,8.35,max_h=52)
rect(M,727,CW,62,PALEAMBER,8,None)
par('<b>Cost model:</b> estimated task USD = (input tokens x input USD/1M + output tokens x output USD/1M) / 1,000,000; 100-task projection = 100 x mean valid task cost. <b>Groq cost remains unreported</b> without verified model-specific rates; the internal US$0.05 guard uses a configurable approximation. The 200,000 TPD quota interrupted the latest batch.',M+12,735,CW-24,8.1,max_h=47)
foot(p)

# P4
p=4;top('04','EU AI Act + accountability review','Five required regulatory questions | Regulation (EU) 2024/1689',p)
section('Provisional assessment for the intended use',158)
rect(M,175,CW,48,PALETEAL,9)
tag('NOT AN ANNEX III HIGH-RISK USE CASE AS DESIGNED',M+10,187,GREEN,WHITE)
par('Routine inbox assistance does not match the listed Annex III high-risk purposes. Classification depends on intended use, context and future deployment; this is <b>not a legal-compliance certification</b>.',M+10,209,CW-20,7.9,max_h=27)
section('Professor\'s five regulatory questions',236)
items=[
 ('01  RISK CLASSIFICATION','Article 6 / Annex III','Non-high-risk for routine email triage as designed. Reassess if repurposed for employment, education access, or other consequential decisions.'),
 ('02  HUMAN OVERSIGHT','Human controls','Every write tool pauses for approve/reject, with edit on configured draft/send actions. Human oversight reduces risk; it cannot guarantee correct authorization.'),
 ('03  TRANSPARENCY','Article 50, where applicable','Clearly identify the tool as AI-assisted; show proposed action and arguments, human decision, execution result and an honest final/partial summary.'),
 ('04  SAFETY & ACCOUNTABILITY','Design safeguards','Input schemas, bounded calls/writes, stop rule, retry policy, idempotency, prompt-injection separation, outcome checks, sanitized audit entries.'),
 ('05  DATA PROTECTION','GDPR, if applicable','Email addresses, subjects and bodies can be personal data. Protect OAuth credentials, restrict use, minimize disclosure; define retention, provider transfer and lawful basis before EU deployment.')]
y=254
for i,(title,ref,body) in enumerate(items):
 rect(M,y,CW,67,WHITE if i%2 else PALE,8)
 tx(title,M+13,y+9,9.7,'LatoB',NAVY)
 rtx(ref,W-M-13,y+10,8,'LatoB',TEAL)
 par(body,M+13,y+29,CW-26,8.6,max_h=36)
 y+=72
section('Postmortem: evidence, shortcomings and action plan',627)
rect(M,646,CW,88,PALEAMBER,9)
par('<b>Lessons:</b> a correct mailbox end state can conceal a wrong tool path; recovery retries must be distinguished from extra writes; independent drafts need order-independent matching. Prompt changes improved some failures, but behavior varies. <b>Remaining gates:</b> finish a quota-unblocked full 32-case run; add explicit draft-count state assertions; independently inspect injection traces; verify a clean clone; review privacy and retention controls.',M+12,656,CW-24,8.45,max_h=69)
section('References and project record',746)
link_text('EU AI Act (EUR-Lex)', 'https://eur-lex.europa.eu/eli/reg/2024/1689',M,765,7.4)
link_text('Article 50', 'https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50',M+155,765,7.4)
link_text('GDPR (EUR-Lex)', 'https://eur-lex.europa.eu/eli/reg/2016/679/oj',M+238,765,7.4)
link_text('Code / reproducibility', 'https://github.com/eyaaba/The-Operator',M+378,765,7.4)
foot(p)
C.save()
print(str(OUT))
