# ============================================================
# PROYECTO YODA - schemas.py
# ============================================================
# PROPÓSITO:
#   Define las estructuras de datos (contratos) para la API.
#   Usa Pydantic para validar automáticamente que los datos
#   tengan el formato correcto.
#
# ENTRADAS: Ninguna (este archivo solo define estructuras)
# SALIDAS:  Clases que otros archivos importan
# ============================================================

from typing import Optional
from pydantic import BaseModel, Field, ConfigDict, ConfigDict

# ------------------------------------------------------------
# ESTRUCTURAS PARA MENSAJES DEL CHAT
# ------------------------------------------------------------

class Message(BaseModel):
    """
    Un mensaje individual en la conversación.
    
    Ejemplo:
        {"role": "user", "content": "Hola, ¿cómo estás?"}
    """
    role: str = Field(
        description="Quién envía el mensaje: 'user', 'assistant', o 'system'"
    )
    content: str = Field(
        description="El texto del mensaje"
    )


# ------------------------------------------------------------
# ESTRUCTURAS PARA PETICIONES (LO QUE EL CLIENTE ENVÍA)
# ------------------------------------------------------------

class ChatRequest(BaseModel):
    """
    Petición para el endpoint /chat.
    
    El cliente envía esto para hablar con YODA.
    
    Ejemplo:
        {
            "messages": [{"role": "user", "content": "Hola"}],
            "skill": "default",
            "model": "ollama/llama3"
        }
    """
    messages: list[Message] = Field(
        description="Lista de mensajes de la conversación"
    )
    skill: Optional[str] = Field(
        default=None,
        description="Nombre del skill a usar (ej: 'default'). Si no se especifica, usa el skill por defecto."
    )
    model: Optional[str] = Field(
        default=None,
        description="Modelo a usar (ej: 'ollama/llama3'). Si no se especifica, usa el modelo por defecto."
    )


# ------------------------------------------------------------
# ESTRUCTURAS PARA RESPUESTAS (LO QUE YODA DEVUELVE)
# ------------------------------------------------------------

class ToolCallResult(BaseModel):
    """
    Resultado de una llamada a herramienta MCP.
    
    Ejemplo:
        {
            "tool_name": "filesystem_read",
            "tool_input": {"path": "/home/user/doc.txt"},
            "tool_output": "Contenido del archivo...",
            "success": true
        }
    """
    tool_name: str = Field(description="Nombre de la herramienta ejecutada")
    tool_input: dict = Field(description="Parámetros que se enviaron a la herramienta")
    tool_output: str = Field(description="Resultado de la herramienta")
    success: bool = Field(description="Si la ejecución fue exitosa")


class UsageMetrics(BaseModel):
    """
    Métricas de uso para monitoreo y debugging.
    
    Ejemplo:
        {
            "input_tokens": 150,
            "output_tokens": 89,
            "elapsed_ms": 1230
        }
    """
    input_tokens: int = Field(description="Tokens consumidos en el input")
    output_tokens: int = Field(description="Tokens generados en el output")
    elapsed_ms: int = Field(description="Tiempo total en milisegundos")


class ChatResponse(BaseModel):
    """
    Respuesta completa del endpoint /chat.
    
    Incluye la respuesta del agente más métricas para debugging.
    
    Ejemplo:
        {
            "response": "¡Hola! Estoy bien, gracias.",
            "tool_calls": [],
            "model_used": "ollama/llama3",
            "skill_used": "default",
            "usage": {"input_tokens": 45, "output_tokens": 12, "elapsed_ms": 500}
        }
    """
    model_config = ConfigDict(protected_namespaces=())

    response: str = Field(description="Respuesta final del agente")
    tool_calls: list[ToolCallResult] = Field(
        default=[],
        description="Lista de herramientas que se ejecutaron (vacía si no usó ninguna)"
    )
    model_used: str = Field(description="Modelo que generó la respuesta")
    skill_used: str = Field(description="Skill que se usó")
    usage: UsageMetrics = Field(description="Métricas de uso")


class HealthResponse(BaseModel):
    """
    Respuesta del endpoint /health para verificar que el servidor está vivo.
    
    Ejemplo:
        {
            "status": "ok",
            "version": "1.0.0",
            "default_model": "ollama/llama3",
            "default_skill": "default"
        }
    """
    status: str = Field(description="Estado del servidor: 'ok' o 'error'")
    version: str = Field(description="Versión de YODA")
    default_model: str = Field(description="Modelo configurado por defecto")
    default_skill: str = Field(description="Skill configurado por defecto")


class SkillInfo(BaseModel):
    """
    Información sobre un skill disponible.
    """
    name: str = Field(description="Nombre del skill")
    description: str = Field(description="Descripción breve")
    version: str = Field(description="Versión del skill")
    mcp_servers: list[str] = Field(description="Servidores MCP que requiere")


class SkillsResponse(BaseModel):
    """
    Respuesta del endpoint /skills listando skills disponibles.
    """
    skills: list[SkillInfo] = Field(description="Lista de skills disponibles")


class ErrorResponse(BaseModel):
    """
    Respuesta cuando ocurre un error.
    
    Ejemplo:
        {
            "error": "model_unavailable",
            "message": "No se pudo conectar con Ollama",
            "details": {"url": "http://localhost:11434"}
        }
    """
    error: str = Field(description="Código de error")
    message: str = Field(description="Mensaje descriptivo del error")
    details: Optional[dict] = Field(
        default=None,
        description="Información adicional para debugging"
    )
