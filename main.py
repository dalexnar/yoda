# ============================================================
# PROYECTO YODA - main.py
# ============================================================
# PROPÓSITO:
#   Servidor FastAPI que expone el agente YODA como API REST.
#   Este es el punto de entrada principal del sistema.
#
# ENDPOINTS:
#   POST /chat     - Enviar mensaje al agente
#   GET  /health   - Verificar estado del servidor
#   GET  /skills   - Listar skills disponibles
#
# EJECUCIÓN:
#   python main.py
#   o
#   uvicorn main:app --reload --host 0.0.0.0 --port 8000
# ============================================================

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    SkillsResponse,
    SkillInfo,
    UsageMetrics,
    ToolCallResult,
    ErrorResponse
)
from config import settings, list_skills
from core import Agent


# ------------------------------------------------------------
# CREAR APLICACIÓN FASTAPI
# ------------------------------------------------------------

app = FastAPI(
    title="YODA Agent API",
    description="Your Own Digital Agent - API REST para interactuar con el agente YODA",
    version=settings.version,
    docs_url="/docs",      # Swagger UI en /docs
    redoc_url="/redoc"     # ReDoc en /redoc
)


# ------------------------------------------------------------
# CONFIGURAR CORS (Cross-Origin Resource Sharing)
# ------------------------------------------------------------
# Esto permite que el agente sea llamado desde navegadores web,
# aplicaciones frontend, u otros dominios.

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # En producción, limitar a dominios específicos
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------
# INSTANCIA GLOBAL DEL AGENTE
# ------------------------------------------------------------
# Creamos una instancia que se reutiliza entre requests.
# Como el agente es stateless, esto es seguro.

agent = Agent()


# ------------------------------------------------------------
# ENDPOINT: POST /chat
# ------------------------------------------------------------

@app.post(
    "/chat",
    response_model=ChatResponse,
    responses={500: {"model": ErrorResponse}},
    summary="Enviar mensaje al agente",
    description="Envía una conversación al agente YODA y recibe una respuesta."
)
async def chat(request: ChatRequest) -> ChatResponse:
    """
    Endpoint principal para interactuar con el agente.
    
    El cliente envía:
    - messages: Lista de mensajes de la conversación
    - skill: (opcional) Nombre del skill a usar
    - model: (opcional) Modelo LLM a usar
    
    El agente devuelve:
    - response: Texto de respuesta
    - tool_calls: Herramientas ejecutadas
    - model_used: Modelo que se usó
    - skill_used: Skill que se usó
    - usage: Métricas de uso
    """
    try:
        # Convertir mensajes de Pydantic a dict
        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        
        # Ejecutar el agente
        result = await agent.run(
            messages=messages,
            skill=request.skill,
            model=request.model
        )
        
        # Convertir tool_calls al formato de respuesta
        tool_calls = [
            ToolCallResult(
                tool_name=tc["tool_name"],
                tool_input=tc["tool_input"],
                tool_output=tc["tool_output"],
                success=tc["success"]
            )
            for tc in result.tool_calls
        ]
        
        # Construir respuesta
        return ChatResponse(
            response=result.response,
            tool_calls=tool_calls,
            model_used=result.model_used,
            skill_used=result.skill_used,
            usage=UsageMetrics(
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                elapsed_ms=result.elapsed_ms
            )
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "agent_error",
                "message": str(e),
                "details": None
            }
        )


# ------------------------------------------------------------
# ENDPOINT: GET /health
# ------------------------------------------------------------

@app.get(
    "/health",
    response_model=HealthResponse,
    summary="Verificar estado del servidor",
    description="Devuelve información sobre el estado del servidor y configuración."
)
async def health() -> HealthResponse:
    """
    Endpoint para verificar que el servidor está funcionando.
    
    Útil para:
    - Monitoreo y alertas
    - Balanceadores de carga
    - Verificación de despliegue
    """
    return HealthResponse(
        status="ok",
        version=settings.version,
        default_model=settings.default_model,
        default_skill=settings.default_skill
    )


# ------------------------------------------------------------
# ENDPOINT: GET /skills
# ------------------------------------------------------------

@app.get(
    "/skills",
    response_model=SkillsResponse,
    summary="Listar skills disponibles",
    description="Devuelve la lista de skills que el agente puede usar."
)
async def skills() -> SkillsResponse:
    """
    Lista todos los skills disponibles en la carpeta skills/.
    
    Cada skill incluye:
    - name: Identificador del skill
    - description: Qué hace el skill
    - version: Versión del skill
    - mcp_servers: Servidores MCP que requiere
    """
    available_skills = list_skills()
    
    return SkillsResponse(
        skills=[
            SkillInfo(
                name=s.name,
                description=s.description,
                version=s.version,
                mcp_servers=s.mcp_servers
            )
            for s in available_skills
        ]
    )


# ------------------------------------------------------------
# ENDPOINT: GET / (raíz)
# ------------------------------------------------------------

@app.get(
    "/",
    summary="Información del API",
    description="Devuelve información básica sobre el API."
)
async def root():
    """
    Endpoint raíz con información básica.
    """
    return {
        "name": "YODA Agent API",
        "version": settings.version,
        "description": "Your Own Digital Agent",
        "docs": "/docs",
        "health": "/health",
        "skills": "/skills"
    }


# ------------------------------------------------------------
# PUNTO DE ENTRADA
# ------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 50)
    print("INICIANDO YODA AGENT API")
    print("=" * 50)
    print(f"Version: {settings.version}")
    print(f"Modelo: {settings.default_model}")
    print(f"Skill: {settings.default_skill}")
    print(f"URL: http://{settings.host}:{settings.port}")
    print(f"Docs: http://{settings.host}:{settings.port}/docs")
    print("=" * 50)
    
    # Iniciar servidor
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=True  # Auto-recarga cuando cambias código (dev mode)
    )
