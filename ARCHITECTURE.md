# YODA - Arquitectura Técnica

## Visión General

YODA (Your Own Digital Agent) es un agente de IA modular, stateless y agnóstico al modelo.

## Dependencias (requirements.txt)

| Librería | Versión | Función |
|----------|---------|---------|
| fastapi | 0.115.0 | Framework web REST |
| uvicorn | 0.30.0 | Servidor ASGI |
| litellm | 1.51.0 | Interfaz universal LLM |
| pydantic | 2.9.0 | Validación de datos |
| pyyaml | 6.0.2 | Parser YAML para skills |
| python-dotenv | 1.0.1 | Carga de variables .env |
| httpx | 0.27.0 | Cliente HTTP async |

### Por que estas librerias?

- **FastAPI + Uvicorn**: Stack moderno, async, con documentacion automatica
- **LiteLLM**: Cambiar entre Ollama/Gemini/OpenAI sin modificar codigo
- **Pydantic**: Contratos de API tipados y validados
- **HTTPX**: Llamadas HTTP no bloqueantes para tools MCP

## Schemas (schemas.py)

Define los contratos de datos usando Pydantic.

### Peticiones (Request)

| Schema | Endpoint | Campos |
|--------|----------|--------|
| ChatRequest | POST /chat | messages, skill, model |

### Respuestas (Response)

| Schema | Endpoint | Campos |
|--------|----------|--------|
| ChatResponse | POST /chat | response, tool_calls, model_used, skill_used, usage |
| HealthResponse | GET /health | status, version, default_model, default_skill |
| SkillsResponse | GET /skills | skills[] |
| ErrorResponse | errores | error, message, details |

### Validacion

Pydantic valida automaticamente:
- Campos obligatorios esten presentes
- Tipos de datos sean correctos
- Valores por defecto se apliquen

## Configuracion (config.py)

Centro de configuracion que carga y expone:

### Fuentes de datos

| Archivo | Que carga | Objeto/Funcion |
|---------|-----------|----------------|
| .env | Variables de entorno | `settings` |
| skills/*.md | Personalidades | `load_skill()` |
| mcp_config.json | Herramientas | `load_mcp_config()` |

### Objeto `settings`
```python
settings.default_model   # "ollama/qwen2.5:7b"
settings.port            # 8049
settings.default_skill   # "default"
settings.ollama_api_base # "http://localhost:11434"
```

### Estructura de un Skill
```
---
name: nombre
description: descripcion
version: 1.0.0
mcp_servers: []        # tools que necesita
---

Contenido markdown = system prompt
```

## Skills (skills/*.md)

Personalidades intercambiables del agente.

### Skills actuales

| Skill | Proposito | Tools | Version |
|-------|-----------|-------|---------|
| default | Tecnico, conoce su arquitectura | fetch, filesystem | 1.1.0 |
| abogado | Legal colombiano, prudente | ninguna | 1.2.1 |
| filosofia | Breve y profundo (max 3 frases) | ninguna | 1.0.0 |
| ligero | Humano, relajado, creativo | ninguna | 1.0.0 |

### Como usar un skill
```bash
curl -X POST http://localhost:8049/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hola"}],"skill":"ligero"}'
```

### Como crear un skill nuevo

1. Crear archivo: `skills/nombre.md`
2. Agregar frontmatter YAML (name, description, version, mcp_servers)
3. Escribir system prompt en Markdown
4. Listo - YODA lo detecta automaticamente

## MCP Config (mcp_config.json)

Define servidores MCP disponibles (herramientas externas).

### Estructura
```json
{
  "servers": {
    "nombre_servidor": {
      "command": "comando a ejecutar",
      "args": ["argumentos"],
      "env": {}
    }
  }
}
```

### Estado actual (V1)

Las tools estan implementadas directamente en `mcp.py`:
- `fetch_url` - Trae contenido de URLs
- `read_file` - Lee archivos
- `write_file` - Escribe archivos
- `list_directory` - Lista directorios

El archivo `mcp_config.json` es un placeholder para V2 cuando se conecten servidores MCP reales.

## MCP Client (mcp.py)

Las "manos" de YODA - implementa herramientas para interactuar con el mundo.

### Tools disponibles (V1)

| Tool | Funcion | Parametros |
|------|---------|------------|
| `read_file` | Lee archivo de texto | `path` |
| `write_file` | Escribe archivo | `path`, `content` |
| `list_directory` | Lista carpeta | `path` |
| `fetch_url` | Trae contenido URL | `url` |

### Clase MCPClient
```python
client = MCPClient()
await client.initialize(["filesystem", "fetch"])  # Carga tools
tools = client.get_tools_for_llm()                # Para el LLM
result = await client.execute_tool("read_file", {"path": "/tmp/x"})
```

### Flujo de ejecucion
```
LLM decide usar tool
        |
        v
core.py llama execute_tool()
        |
        v
mcp.py ejecuta la funcion real
        |
        v
Devuelve ToolResult (success, output, error)
        |
        v
core.py pasa resultado al LLM
```

### Nota sobre async

Todas las tools son `async` para no bloquear mientras esperan I/O (red, disco).

## LLM Client (llm.py)

Traductor universal para modelos de lenguaje usando LiteLLM.

### Modelos soportados

| Proveedor | Formato | Ejemplo |
|-----------|---------|---------|
| Ollama (local) | `ollama/modelo` | `ollama/qwen2.5:7b` |
| Google Gemini | `gemini/modelo` | `gemini/gemini-1.5-pro` |
| OpenAI | `openai/modelo` | `openai/gpt-4o` |

### Funcion principal
```python
response = await completion(
    messages=[{"role": "user", "content": "Hola"}],
    model="ollama/qwen2.5:7b",
    tools=[...]  # opcional
)

print(response.content)      # Texto de respuesta
print(response.tool_calls)   # Tools que quiere usar
print(response.input_tokens) # Tokens consumidos
print(response.elapsed_ms)   # Tiempo en ms
```

### Cambiar de modelo

Solo edita `.env`:
```
YODA_DEFAULT_MODEL=gemini/gemini-1.5-pro
```

Sin cambiar codigo.

## Core (core.py)

El cerebro de YODA - orquesta todo el flujo de ejecucion.

### Clase Agent
```python
agent = Agent()
response = await agent.run(
    messages=[{"role": "user", "content": "Hola"}],
    skill="abogado",
    model="ollama/qwen2.5:7b"
)
```

### Flujo de ejecucion

1. Cargar skill → system prompt
2. Inicializar MCP → tools disponibles
3. Llamar LLM → respuesta o tool_calls
4. Si hay tool_calls → ejecutar tools
5. Volver al paso 3 hasta respuesta final
6. Devolver AgentResponse con metricas

### Protecciones anti-loop

| Proteccion | Funcion |
|------------|---------|
| `max_tool_iterations=5` | Maximo 5 intentos |
| `allowed_tools` | Solo tools reales |
| `seen_calls` | No repetir misma tool |
| `wants_tools` | Solo si usuario pide tools |
| `tool_errors >= 2` | Forzar respuesta |

### AgentResponse
```python
@dataclass
class AgentResponse:
    response: str        # Texto final
    tool_calls: list     # Tools ejecutadas
    model_used: str      # Modelo usado
    skill_used: str      # Skill usado
    input_tokens: int    # Tokens entrada
    output_tokens: int   # Tokens salida
    elapsed_ms: int      # Tiempo total
```

## API Server (main.py)

Servidor FastAPI - punto de entrada del sistema.

### Endpoints

| Metodo | Ruta | Funcion | Request | Response |
|--------|------|---------|---------|----------|
| GET | `/` | Info basica | - | JSON info |
| GET | `/health` | Estado servidor | - | HealthResponse |
| GET | `/skills` | Listar skills | - | SkillsResponse |
| POST | `/chat` | Hablar con YODA | ChatRequest | ChatResponse |

### Ejemplo de uso
```bash
# Health check
curl http://localhost:8049/health

# Listar skills
curl http://localhost:8049/skills

# Chat
curl -X POST http://localhost:8049/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hola"}],"skill":"ligero"}'
```

### Documentacion automatica

- Swagger UI: http://localhost:8049/docs
- ReDoc: http://localhost:8049/redoc

### CORS

Configurado para aceptar peticiones de cualquier origen (`allow_origins=["*"]`).
En produccion, limitar a dominios especificos.

### Ejecucion
```bash
# Opcion 1: Directo
python main.py

# Opcion 2: Con uvicorn
uvicorn main:app --reload --host 0.0.0.0 --port 8049
```
