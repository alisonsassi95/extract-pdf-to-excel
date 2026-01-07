# main.py - CÓDIGO COMPLETO
import os
import io
import re
import base64
import tempfile
from datetime import datetime, timedelta
from typing import Dict
from fastapi import FastAPI, Request, UploadFile, File, HTTPException, Depends, Form
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import pytesseract
from pdf2image import convert_from_bytes
import pandas as pd
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel

import secrets
import time
import shutil
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Config
SECRET_KEY = secrets.token_hex(32)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

app = FastAPI(title="API Extração Propostas Seguro", version="1.0.0")

templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

# Usuários simples (produção: use DB)
fake_users_db = {
    "admin": {
        "username": "admin",
        "hashed_password": "$2b$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi",  # senha123 HASHED
    }
}

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: str | None = None

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_user(db, username: str):
    if username in db:
        user_dict = db[username]
        return user_dict

def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=401,
        detail="Não foi possível validar credenciais",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except JWTError:
        raise credentials_exception
    user = get_user(fake_users_db, username=token_data.username)
    if user is None:
        raise credentials_exception
    return user

def extrair_dados_proposta(texto: str) -> Dict:
    """Extrai campos específicos com regex flexíveis."""
    dados = {
        'data_extracao': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'numero_proposta': 'N/A',
        'nome_segurado': 'N/A',
        'cpf': 'N/A',
        'premio_total': 'N/A',
        'vigencia_inicio': 'N/A',
        'vigencia_fim': 'N/A',
        'seguradora': 'N/A'
    }
    
    # Número da proposta (flexível)
    padrao = r'(?:número|proposta|nº|no)\s*(da\s*)?(proposta)?[:\s]*(\d{1,20})'
    match = re.search(padrao, texto, re.IGNORECASE)
    if match: dados['numero_proposta'] = match.group(3)
    
    # Nome segurado
    padrao = r'(?:nome|segurado|contratante)[:\s]*([A-ZÀ-Ú][a-zà-ú\s]{5,60}[A-ZÀ-Ú]?)'
    match = re.search(padrao, texto, re.IGNORECASE)
    if match: dados['nome_segurado'] = match.group(1).strip()
    
    # CPF
    padrao = r'\b(\d{3}[.-]?\d{3}[.-]?\d{3}[.-]?\d{2})\b'
    match = re.search(padrao, texto)
    if match: dados['cpf'] = match.group(1)
    
    # Prêmio total
    padrao = r'(?:pr[eê]mio|valor|total)[:\s]*[R\$]?\s*([\d.,]+)'
    match = re.search(padrao, texto, re.IGNORECASE)
    if match: dados['premio_total'] = match.group(1)
    
    # Vigência
    padrao = r'(?:vige?ncia?\s*(?:in[ií]cio|de)?[:\s]*)(\d{2}/\d{2}/\d{4})'
    matches = re.findall(padrao, texto, re.IGNORECASE)
    if matches:
        dados['vigencia_inicio'] = matches[0]
        if len(matches) > 1: dados['vigencia_fim'] = matches[1]
    
    # Seguradora (exemplos comuns)
    seguradoras = ['porto seguro', 'bradesco', 'sul américa', 'havanna']
    for seg in seguradoras:
        if seg.lower() in texto.lower():
            dados['seguradora'] = seg.title()
            break
    
    return dados

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = get_user(fake_users_db, form_data.username)
    if not user or not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=401,
            detail="Credenciais incorretas",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user["username"]}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/health")
async def health():
    return {"status": "healthy", "service": "api-propostas-seguro"}


@app.post("/to-base64")
async def file_to_base64(pdf: UploadFile = File(...)):
    """
    Converte arquivo PDF em base64 para usar em /extrair-base64
    """
    conteudo = await pdf.read()
    
    # Validações
    if not pdf.filename.lower().endswith('.pdf'):
        raise HTTPException(400, "Apenas PDFs")
    if len(conteudo) > 10_000_000:  # 10MB
        raise HTTPException(413, "Arquivo muito grande")
    if not conteudo.startswith(b'%PDF'):
        raise HTTPException(400, "Não é PDF válido")
    
    # Gera base64
    base64_data = base64.b64encode(conteudo).decode('utf-8')
    
    return {
        "filename": pdf.filename,
        "size_bytes": len(conteudo),
        "base64_pdf": f"data:application/pdf;base64,{base64_data}",
        "base64_puro": base64_data  # Para /extrair-base64 direto
    }

@app.post("/extrair-proposta")
async def extrair_proposta(
    pdf: UploadFile = File(...),
    current_user: str = Depends(get_current_user)
):
    if not pdf.filename.lower().endswith('.pdf'):
        raise HTTPException(400, "Arquivo deve ser PDF")
    
    conteudo = await pdf.read()
    
    # PDF → Imagens → OCR (português)
    imagens = convert_from_bytes(conteudo, dpi=300)
    texto_completo = ""
    for img in imagens:
        texto = pytesseract.image_to_string(img, lang='por')
        texto_completo += texto + "\n"
    
    # Extrair campos pré-definidos
    dados = extrair_dados_proposta(texto_completo)
    
    # Excel: colunas fixas, 1 linha
    df = pd.DataFrame([dados])
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Proposta')
    output.seek(0)
    
    filename = f"proposta_{dados.get('numero_proposta', 'sem_numero')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )

@app.post("/extrair-base64")
async def extrair_base64(
    base64_pdf: str,  # "data:application/pdf;base64,JVBERi0xLjQK..."
    current_user: str = Depends(get_current_user)
):
    try:
        # Extrair base64 puro
        if base64_pdf.startswith('data:'):
            base64_pdf = base64_pdf.split(',')[1]
        
        # Decode para bytes
        pdf_bytes = base64.b64decode(base64_pdf)
        
        # Mesmo pipeline OCR!
        imagens = convert_from_bytes(pdf_bytes, dpi=300)
        texto_completo = ""
        for img in imagens:
            texto = pytesseract.image_to_string(img, lang='por')
            texto_completo += texto + "\n"
        
        # Regex extração
        dados = extrair_dados_proposta(texto_completo)
        
        # Excel bytes
        df = pd.DataFrame([dados])
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Proposta')
        output.seek(0)
        
        filename = f"proposta_{dados.get('numero_proposta', 'base64')}.xlsx"
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    except Exception as e:
        raise HTTPException(400, f"Erro PDF base64: {str(e)}")

class PDFHandler(FileSystemEventHandler):
    def on_created(self, event):
        if event.is_directory:
            return
        if event.src_path.lower().endswith('.pdf'):
            process_pdf(event.src_path)

def process_pdf(pdf_path):
    try:
        # Extract file name
        file_name = os.path.basename(pdf_path)

        # Read and process PDF
        with open(pdf_path, 'rb') as pdf_file:
            pdf_content = pdf_file.read()
        imagens = convert_from_bytes(pdf_content, dpi=300)
        texto_completo = ""
        for img in imagens:
            texto = pytesseract.image_to_string(img, lang='por')
            texto_completo += texto + "\n"

        # Extract data
        dados = extrair_dados_proposta(texto_completo)

        # Save to Excel
        df = pd.DataFrame([dados])
        resultado_path = os.path.join('resultado', f"{file_name.replace('.pdf', '')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
        with pd.ExcelWriter(resultado_path, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Proposta')

        # Move processed PDF
        processado_path = os.path.join('processado', file_name)
        shutil.move(pdf_path, processado_path)
        print(f"Processed and moved: {file_name}")

    except Exception as e:
        print(f"Error processing {pdf_path}: {e}")

if __name__ == "__main__":
    entrada_path = 'entrada'
    os.makedirs(entrada_path, exist_ok=True)
    os.makedirs('resultado', exist_ok=True)
    os.makedirs('processado', exist_ok=True)

    event_handler = PDFHandler()
    observer = Observer()
    observer.schedule(event_handler, entrada_path, recursive=False)
    observer.start()

    print("Monitoring 'entrada' folder for new PDFs...")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()

    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
