import os, json, re
from typing import Optional
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pypdf import PdfReader
from docx import Document
from io import BytesIO

load_dotenv()
app = FastAPI(title='HIREMIND AI API', version='2.0.0')
origins = [x.strip() for x in os.getenv('ALLOWED_ORIGINS','http://localhost:5173').split(',') if x.strip()]
# localhost / 127.0.0.1 / LAN IPs (any port) are always allowed for dev; extra origins (e.g. deployed site) come from ALLOWED_ORIGINS
dev_regex = r'^https?://(localhost|127\.0\.0\.1|\[::1\]|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$'
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_origin_regex=dev_regex, allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

@app.get('/')
def root(): return {'name':'HIREMIND AI API','status':'running','version':'2.0.0'}
@app.get('/health')
def health(): return {'ok':True}
@app.get('/api/config-status')
def config_status(): return {'ai_configured':bool(os.getenv('AI_API_KEY')),'provider':os.getenv('AI_PROVIDER','not-configured'),'model':os.getenv('AI_MODEL','not-configured')}

def extract_text(filename: str, data: bytes) -> str:
    ext = filename.lower().rsplit('.',1)[-1] if '.' in filename else ''
    try:
        if ext == 'pdf':
            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted:
                try: reader.decrypt('')
                except Exception: raise HTTPException(400, 'Ye PDF password-protected hai. Password hata kar ya TXT/DOCX upload karein.')
            text = '\n'.join((p.extract_text() or '').strip() for p in reader.pages).strip()
            if not text:
                raise HTTPException(400, 'Is PDF mein text layer nahi hai (ye scanned/photo wali PDF ho sakti hai). Resume ka text copy karke paste karein ya DOCX/TXT upload karein.')
            return text[:30000]
        if ext == 'docx':
            doc = Document(BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        parts.append(cell.text)
            return '\n'.join(x for x in parts if x and x.strip())[:30000]
        if ext in ('txt','md'):
            return data.decode('utf-8', errors='ignore')[:30000]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f'Resume read nahi ho paya: {e}')
    raise HTTPException(400, 'Sirf PDF, DOCX aur TXT resume supported hain.')

async def ask_ai(system: str, prompt: str) -> Optional[str]:
    key=os.getenv('AI_API_KEY'); base=os.getenv('AI_BASE_URL','https://api.openai.com/v1').rstrip('/')
    if not key: return None
    model=os.getenv('AI_MODEL','gpt-4o-mini')
    payload={'model':model,'temperature':0.2,'messages':[{'role':'system','content':system},{'role':'user','content':prompt}]}
    import asyncio
    last=None
    for attempt in range(4):
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                r=await client.post(base+'/chat/completions',headers={'Authorization':f'Bearer {key}'},json=payload)
                if r.status_code in (429,503) and attempt<3:
                    last=r; await asyncio.sleep(2**attempt*2); continue
                r.raise_for_status(); return r.json()['choices'][0]['message']['content']
        except httpx.HTTPStatusError as e:
            raise HTTPException(502, f'AI provider error: {str(e)[:300]}')
        except Exception as e:
            last=e
            if attempt<3: await asyncio.sleep(2**attempt*2); continue
            raise HTTPException(502, f'AI provider error: {str(e)[:300]}')
    raise HTTPException(502, f'AI provider error: {str(last)[:300]}')

def fallback_score(jd: str, resume: str):
    words=lambda s:set(re.findall(r'[a-zA-Z+#.]{2,}',s.lower()))
    a,b=words(jd),words(resume); hits=sorted(a & b)
    score=round(100*len(hits)/max(1,min(len(a),35)))
    return {'score':min(score,100),'matched_skills':hits[:20],'missing_skills':sorted(a-b)[:15], 'summary':'Keyword-based preliminary match. AI key add karne par detailed analysis milega.','strengths':hits[:8],'concerns':['Resume/JD ko HR manually verify kare.'],'recommendation':'Review' if score>=35 else 'Needs Review'}

@app.post('/api/parse-resume')
async def parse_resume(file: UploadFile=File(...)):
    data=await file.read(); text=extract_text(file.filename or 'resume.txt',data)
    if not text.strip(): raise HTTPException(400,'File se readable text nahi mila.')
    return {'filename':file.filename,'text':text}

@app.post('/api/screen')
async def screen(jd: str=Form(...), resume: str=Form(...), candidate_name: str=Form('Candidate')):
    system='You are a fair recruitment assistant. Assess only job-related evidence. Never infer or score age, gender, caste, religion, disability, photo, marital status, or other protected traits. Missing information is unknown, not automatically negative. Return valid JSON only with keys score (0-100), matched_skills (array), missing_skills (array), summary, strengths (array), concerns (array), recommendation (Shortlist/Review/Not a match). This is decision support; human HR makes final decisions.'
    result=await ask_ai(system, f'Job description:\n{jd[:12000]}\n\nCandidate: {candidate_name}\nResume text:\n{resume[:20000]}')
    if result:
        try:
            clean=re.sub(r'^```(?:json)?|```$','',result.strip(),flags=re.I|re.M).strip(); data=json.loads(clean)
            data['score']=max(0,min(100,int(data.get('score',0)))); data['mode']='AI'; return data
        except Exception: raise HTTPException(502,'AI ne valid JSON response nahi diya. Dobara try karein.')
    data=fallback_score(jd,resume); data['mode']='keyword-fallback'; return data

@app.post('/api/generate')
async def generate(kind: str=Form(...), details: str=Form(...)):
    if kind not in ('job-ad','interview'): raise HTTPException(400,'Invalid generation type')
    if kind=='job-ad': system='You are an expert HR copywriter. Write a clear, inclusive job advertisement with role, responsibilities, required skills, qualifications, location/work mode, and how to apply. Do not invent salary or company facts; mark unknown fields as [Add details].'
    else: system='You are an expert interviewer. Generate structured, job-relevant interview questions grouped into technical, experience, problem-solving and communication. Include what a strong answer should demonstrate. Avoid protected/personal questions.'
    result=await ask_ai(system,details)
    if result: return {'content':result,'mode':'AI'}
    if kind=='job-ad':
        return {'mode':'template','content':f"WE ARE HIRING: [Job Title]\n\nAbout the role\n{details}\n\nResponsibilities\n- [Add key responsibilities]\n\nRequired skills\n- [Add required skills]\n\nLocation / Work mode: [Add details]\nCompensation: [Add details]\n\nHow to apply\n[Add application instructions]\n\nWe welcome applications from qualified candidates of all backgrounds."}
    return {'mode':'template','content':f"Interview plan for: {details}\n\n1. Tell us about a relevant project you have worked on.\n2. Which job-related skills would you use for this role? Give an example.\n3. Describe a challenging work problem and how you approached it.\n4. How do you prioritize tasks under a deadline?\n5. What would you focus on in your first 30 days?\n\nEvaluate answers against role requirements and consistent criteria."}
