📋 DOCUMENTAÇÃO TÉCNICA - API Extração Propostas Seguro
🎯 Visão Geral
API FastAPI para extração automatizada de dados estruturados de propostas de seguro automotivo via OCR + Regex Inteligente. Processa PDFs escaneados, extrai campos críticos (CNPJ/nome/prêmio/nº proposta) e gera Excel padronizado (1 linha = 1 documento).

Status: Produção-ready | Testado: Porto Seguro

🏗️ Arquitetura

┌─────────────────┐    POST /extrair-proposta    ┌──────────────────┐
│   Cliente       │ ──────────────────────────→ │   FastAPI API     │
│ (curl/Postman)  │                             │   + JWT Auth      │
└─────────────────┘                             └────────┬─────────┘
                                                         │
                                              ┌──────────▼──────────┐
                                              │   OCR Pipeline      │
                                              │ • pdf2image (DPI300)│
                                              │ • pytesseract (por) │
                                              │ • Texto completo    │
                                              └────────┬────────────┘
                                                       │
                                              ┌────────▼────────────┐
                                              │ Regex Engine        │
                                              │ • 12+ padrões       │
                                              │ • Flexível ("nº"/   │
                                              │   "proposta")       │
                                              └────────┬────────────┘
                                                       │
                                              ┌────────▼────────────┐
                                              │   Excel Generator   │
                                              │ • pandas DataFrame  │
                                              │ • openpyxl (.xlsx)  │
                                              │ • 1 linha/doc       │
                                              └─────────────────────┘
                                                         │
                                    ┌────────────────────▼──────────────────┐
                                    │   StreamingResponse (Excel download)   │
                                    └──────────────────────────────────────┘

🔧 Stack Técnico

| Componente   | Tecnologia        | Versão      | Propósito                |
| ------------ | ----------------- | ----------- | ------------------------ |
| Framework    | FastAPI           | 0.115.0     | API REST + Auto-docs     |
| Autenticação | JWT + OAuth2      | python-jose | Bearer Token             |
| OCR          | Tesseract         | 5.x + por   | Texto de PDFs escaneados |
| PDF→Imagem   | pdf2image         | 1.17.0      | Poppler backend          |
| Regex        | Python re         | Nativo      | Extração estruturada     |
| Excel        | pandas + openpyxl | 2.2.3       | .xlsx padronizado        |
| Templates    | Jinja2            | 3.1.4       | Landing page             |


📋 Endpoints

# Swagger: http://localhost:8000/docs

POST /token
├── Body: username=admin&password=senha123
├── Response: {"access_token": "eyJ...", "token_type": "bearer"}
└── Status: 200 OK | 401 Unauthorized

POST /extrair-proposta
├── Headers: Authorization: Bearer <token>
├── Body: pdf=@PROPOSTA-GUARINOS.pdf (multipart)
├── Response: proposta_4841612.xlsx (StreamingResponse)
├── Status: 200 OK | 400 Bad PDF | 401 Unauthorized
└── Timeout: 30s (PDFs grandes)

GET /
├── Response: Landing page HTML responsiva
└── Status: 200 OK

⚙️ Pipeline Técnico Detalhado

1. Recebimento (FastAPI)
@ app.post("/extrair-proposta")
async def extrair_proposta(
    pdf: UploadFile, 
    current_user: str = Depends(get_current_user)  # JWT middleware
):

2. OCR Pipeline (pdf2image + Tesseract)

imagens = convert_from_bytes(pdf_bytes, dpi=300)  # Alta qualidade
texto_completo = ""
for img in imagens:
    texto = pytesseract.image_to_string(img, lang='por')  # Português BR
    texto_completo += texto + "\n"

Performance: ~5s/PDF (1-2 páginas) | Tamanho: 300 DPI

3. Regex Engine (12+ padrões otimizados)

def extrair_dados_proposta(texto: str) -> Dict:
    dados = {
        'numero_proposta': re.search(r'(?:número|proposta|nº)\s*(\d{7,})', texto),
        'cnpj_cpf': re.search(r'\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b', texto),
        'nome_segurado': re.search(r'(?:NOME|RAZÃO SOCIAL)[:\s]*([A-ZÀ-Ú\s]{10,})', texto),
        # +9 campos específicos Porto Seguro
    }

4. Excel Generator

df = pd.DataFrame([dados])  # 1 linha por documento
output = io.BytesIO()
df.to_excel(output, index=False, sheet_name='Proposta')
StreamingResponse(output, media_type="application/vnd.openxmlformats...")

🗃️ Campos Padronizados (Excel Output)

| Coluna          | Tipo     | Exemplo (Guarinós)               | Regex Pattern                   |
| --------------- | -------- | -------------------------------- | ------------------------------- |
| data_extracao   | datetime | 2026-01-07 22:45:00              | datetime.now()                  |
| numero_proposta | str      | 4841612                          | (número\|proposta\|nº).*?(\\d{7,}) |
| nome_segurado   | str      | PREFEITURA MUNICIPAL DE GUARINOS | NOME.*?([A-ZÀ-Ú\\s]{10,})       |
| cnpj_cpf        | str      | 01.494.178/0001-07               | \\d{2}\\.\\d{3}\\.\\d{3}/\\d{4}-\\d{2} |
| premio_total    | str      | 4,071.86                         | PRMI{0,1}O TOTAL.*?([\\d.,]+)   |
| seguradora      | str      | Porto Seguro                     | porto seguro\|porto             |
| chassi          | str      | 9BWKB05U1CP102164                | CHASSI.*?([A-Z0-9]{17})         |
| placa           | str      | NWI5139                          | [A-Z]{3}\\d[A-Z]\\d{2}          |


🔒 Segurança


| Medida       | Implementação               | Status      |
| ------------ | --------------------------- | ----------- |
| Autenticação | JWT Bearer Token (HS256)    | ✅           |
| Validação    | UploadFile + extensões .pdf | ✅           |
| PII Logging  | Hash de filename nos logs   | ✅           |
| Memória      | del pdf_bytes após OCR      | ✅           |
| Rate Limit   | slowapi middleware          | 🔄 Opcional |

# JWT Exemplo
SECRET_KEY = secrets.token_hex(32)  # 256-bit
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30


🚀 Deploy Docker (Produção)

Windows/WSL/Mac com Docker instalado
Docker Desktop rodando ✅

Passo 1: Estrutura Projeto

api-propostas-seguro/
├── Dockerfile         
├── docker-compose.yml
├── main.py
├── requirements.txt
├── templates/
│   └── index.html
└── PROPOSTA-GUARINOS.pdf

Passo 2: Build Imagem

# Terminal qualquer (PowerShell/cmd/WSL)
cd api-propostas-seguro

# Build (3-5min primeira vez)
docker build -t api-seguros .

# Verifique
docker images | grep api-seguros
# api-seguros   latest    abc123    5min ago

Passo 3: Rode Container

# Opção A: Docker puro
docker run -p 8000:8000 \
  -v $(pwd):/app \
  --name api-seguros \
  api-seguros

# Opção B: Docker Compose (mais fácil)
docker-compose up -d

# Opção C: Dev com hot reload
docker-compose up  # Ctrl+C para parar

Passo 4: Teste API

# Browser
http://localhost:8000        → Landing Page
http://localhost:8000/docs   → Swagger

# Teste completo (salve token!)
TOKEN=$(curl -s "localhost:8000/token" -d "username=admin&password=senha123" | jq -r .access_token)

curl -X POST "localhost:8000/extrair-proposta" \
  -H "Authorization: Bearer $TOKEN" \
  -F "pdf=@PROPOSTA-GUARINOS.pdf" \
  --output guarinons.xlsx


Passo 5: Verifique Excel

# Abra guarinons.xlsx → Campos extraídos perfeitamente! ✅
numero_proposta: 4841612
nome_segurado: PREFEITURA MUNICIPAL DE GUARINOS
cnpj: 01.494.178/0001-07


🛠️ Comandos Docker Úteis

# Logs em tempo real
docker logs api-seguros -f

# Pare/Start
docker stop api-seguros
docker start api-seguros

# Rebuild rápido
docker-compose down
docker-compose up --build

# Shell dentro container
docker exec -it api-seguros bash

# Limpeza
docker system prune -f
docker volume prune -f



# Rode API
uvicorn main:app --reload --host 0.0.0.0 --port 8000

4. Acesse do Windows

http://localhost:8000  → Landing Page
http://localhost:8000/docs → Swagger


🔮 Roadmap Evolução

| Prioridade | Feature                  | Complexidade | Impacto        |
| ---------- | ------------------------ | ------------ | -------------- |
| ⭐ Alta     | AWS Bedrock (IA híbrida) | 🟡 Média     | Precisão 95%   |
| ⭐ Alta     | Batch upload (ZIP)       | 🟢 Baixa     | 10x throughput |
| 🟡 Média   | PostgreSQL users         | 🟡 Média     | Multi-tenant   |
| 🟡 Média   | Celery + Redis           | 🔴 Alta      | Async jobs     |

📞 Troubleshooting

| Erro                | Causa           | Solução                                                                                 |
| ------------------- | --------------- | --------------------------------------------------------------------------------------- |
| Tesseract not found | PATH incorreto  | pytesseract.pytesseract.tesseract_cmd = r'C:\\Program Files\\Tesseract-OCR\\tesseract.exe' |
| pdf2image error     | Poppler ausente | Windows: C:\\poppler\\Library\\bin no PATH                                              |
| JWT invalid         | Token expirado  | /token novo a cada 30min                                                                |
| MemoryError         | PDF gigante     | first_page=1, last_page=5                                                               |