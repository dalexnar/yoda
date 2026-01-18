# ============================================================
# PROYECTO YODA - llm.py
# ============================================================
# PROPÓSITO:
#   Abstrae la comunicación con modelos de lenguaje (LLMs).
#   Usa LiteLLM para soportar múltiples proveedores con una
#   única interfaz: Ollama (local), Gemini, OpenAI, etc.
#
# ENTRADAS:
#   - messages: Lista de mensajes de la conversación
#   - model: Identificador del modelo (ej: "ollama/llama3")
#   - tools: Lista opcional de herramientas disponibles
#
# SALIDAS:
#   - LLMResponse: Objeto con la respuesta y métricas
# ============================================================

import os
import time
from dataclasses import dataclass, field
from typing import Optional
import litellm

# Importamos la configuración
from config import settings


# ------------------------------------------------------------
# CONFIGURACIÓN DE LITELLM
# ------------------------------------------------------------

# Silenciar logs verbosos de LiteLLM (opcional)
litellm.set_verbose = False

# Configurar la URL de Ollama para modelos locales
# LiteLLM usa esta variable de entorno automáticamente
os.environ["OLLAMA_API_BASE"] = settings.ollama_api_base

# Configurar API keys si están disponibles
if settings.gemini_api_key:
    os.environ["GEMINI_API_KEY"] = settings.gemini_api_key

if settings.openai_api_key:
    os.environ["OPENAI_API_KEY"] = settings.openai_api_key


# ------------------------------------------------------------
# ESTRUCTURAS DE DATOS
# ------------------------------------------------------------

@dataclass
class ToolCall:
    """
    Representa una llamada a herramienta solicitada por el LLM.
    
    Cuando el modelo decide usar una herramienta, devuelve esto
    en lugar de (o además de) texto.
    
    Ejemplo:
        ToolCall(
            id="call_123",
            name="filesystem_read",
            arguments={"path": "/home/user/doc.txt"}
        )
    """
    id: str                    # ID único de la llamada
    name: str                  # Nombre de la herramienta
    arguments: dict            # Argumentos para la herramienta


@dataclass
class LLMResponse:
    """
    Respuesta completa de una llamada al LLM.
    
    Contiene:
    - content: El texto de respuesta (puede ser None si solo hay tool_calls)
    - tool_calls: Lista de herramientas que el modelo quiere usar
    - input_tokens: Tokens consumidos en el input
    - output_tokens: Tokens generados
    - elapsed_ms: Tiempo total de la llamada
    - model: Modelo que se usó realmente
    """
    content: Optional[str] = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    elapsed_ms: int = 0
    model: str = ""


# ------------------------------------------------------------
# FUNCIÓN PRINCIPAL: COMPLETION
# ------------------------------------------------------------

async def completion(
    messages: list[dict],
    model: Optional[str] = None,
    tools: Optional[list[dict]] = None
) -> LLMResponse:
    """
    Envía mensajes a un LLM y obtiene una respuesta.
    
    Esta función es AGNÓSTICA al proveedor. Puedes usar:
    - "ollama/llama3" → Modelo local en Ollama
    - "ollama/qwen2:7b" → Otro modelo local
    - "gemini/gemini-1.5-pro" → Google Gemini
    - "openai/gpt-4o" → OpenAI GPT-4
    
    Args:
        messages: Lista de mensajes en formato OpenAI:
                  [{"role": "user", "content": "Hola"}]
        model: Identificador del modelo. Si es None, usa el default.
        tools: Lista de herramientas en formato OpenAI (opcional).
        
    Returns:
        LLMResponse con el contenido, tool_calls, y métricas.
        
    Raises:
        Exception: Si el modelo no responde o hay error de conexión.
    
    Ejemplo de uso:
        response = await completion(
            messages=[{"role": "user", "content": "¿Qué hora es?"}],
            model="ollama/llama3"
        )
        print(response.content)
    """
    
    # Usar modelo por defecto si no se especifica
    model = model or settings.default_model
    
    # Marcar tiempo de inicio
    start_time = time.time()
    
    # Preparar argumentos para LiteLLM
    kwargs = {
        "model": model,
        "messages": messages,
    }
    
    # Agregar tools solo si se proporcionan
    # (algunos modelos no soportan tools vacíos)
    if tools:
        kwargs["tools"] = tools
    
    # Llamar a LiteLLM (async)
    # acompletion es la versión asíncrona de completion
    response = await litellm.acompletion(**kwargs)
    
    # Calcular tiempo transcurrido
    elapsed_ms = int((time.time() - start_time) * 1000)
    
    # Extraer el mensaje de respuesta
    message = response.choices[0].message
    
    # Extraer tool_calls si existen
    tool_calls = []
    if hasattr(message, "tool_calls") and message.tool_calls:
        for tc in message.tool_calls:
            # Parsear los argumentos JSON a diccionario
            import json
            try:
                args = json.loads(tc.function.arguments)
            except (json.JSONDecodeError, AttributeError):
                args = {}
            
            tool_calls.append(ToolCall(
                id=tc.id or "",
                name=tc.function.name,
                arguments=args
            ))
    
    # Extraer métricas de uso
    usage = response.usage
    input_tokens = usage.prompt_tokens if usage else 0
    output_tokens = usage.completion_tokens if usage else 0
    
    # Construir y devolver respuesta
    return LLMResponse(
        content=message.content,
        tool_calls=tool_calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        elapsed_ms=elapsed_ms,
        model=model
    )


# ------------------------------------------------------------
# FUNCIÓN AUXILIAR: VERIFICAR CONEXIÓN
# ------------------------------------------------------------

async def check_model_connection(model: Optional[str] = None) -> bool:
    """
    Verifica si podemos conectar con el modelo especificado.
    
    Envía un mensaje simple y verifica que responda.
    
    Args:
        model: Modelo a verificar. Si es None, usa el default.
        
    Returns:
        True si la conexión funciona, False si no.
        
    Ejemplo:
        is_ok = await check_model_connection("ollama/llama3")
        if not is_ok:
            print("No se pudo conectar con Ollama")
    """
    model = model or settings.default_model
    
    try:
        response = await completion(
            messages=[{"role": "user", "content": "Di solo 'ok'"}],
            model=model
        )
        return response.content is not None
    except Exception:
        return False


# ------------------------------------------------------------
# FUNCIÓN AUXILIAR: FORMATEAR TOOLS PARA LITELLM
# ------------------------------------------------------------

def format_tools_for_llm(tools: list[dict]) -> list[dict]:
    """
    Formatea herramientas MCP al formato que espera LiteLLM/OpenAI.
    
    El formato de entrada (MCP) es:
        {
            "name": "read_file",
            "description": "Lee un archivo",
            "inputSchema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"]
            }
        }
    
    El formato de salida (OpenAI) es:
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Lee un archivo",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"]
                }
            }
        }
    
    Args:
        tools: Lista de herramientas en formato MCP
        
    Returns:
        Lista de herramientas en formato OpenAI
    """
    formatted = []
    
    for tool in tools:
        formatted.append({
            "type": "function",
            "function": {
                "name": tool.get("name", ""),
                "description": tool.get("description", ""),
                "parameters": tool.get("inputSchema", {
                    "type": "object",
                    "properties": {},
                    "required": []
                })
            }
        })
    
    return formatted


# ------------------------------------------------------------
# PRUEBA RÁPIDA
# ------------------------------------------------------------

if __name__ == "__main__":
    import asyncio
    
    async def test():
        print("Probando conexión con el modelo...")
        print(f"Modelo: {settings.default_model}")
        print(f"Ollama URL: {settings.ollama_api_base}")
        print("-" * 40)
        
        # Verificar conexión
        is_connected = await check_model_connection()
        
        if is_connected:
            print("✓ Conexión exitosa!")
            
            # Probar una conversación simple
            print("\nProbando conversación...")
            response = await completion(
                messages=[
                    {"role": "user", "content": "Di 'Hola, soy YODA' y nada más."}
                ]
            )
            print(f"Respuesta: {response.content}")
            print(f"Tokens: {response.input_tokens} in, {response.output_tokens} out")
            print(f"Tiempo: {response.elapsed_ms}ms")
        else:
            print("✗ No se pudo conectar con el modelo.")
            print("\nPosibles causas:")
            print("  1. Ollama no está corriendo")
            print("  2. El modelo no está descargado")
            print("  3. La URL de Ollama es incorrecta")
            print("\nPara iniciar Ollama, ejecuta: ollama serve")
            print(f"Para descargar el modelo: ollama pull llama3")
    
    # Ejecutar la prueba
    asyncio.run(test())
