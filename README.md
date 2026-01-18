# YODA - Your Own Digital Agent

Agente de IA modular, stateless y agnostico al modelo.

## Inicio rapido
```bash
cd ~/proyectos/yoda
source venv/bin/activate
python main.py
```

## Probar
```bash
# Health check
curl http://localhost:8049/health

# Chat simple
curl -X POST http://localhost:8049/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hola"}]}'

# Chat con skill especifico
curl -X POST http://localhost:8049/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hola"}],"skill":"ligero"}'
```

## Skills disponibles

| Skill | Proposito |
|-------|-----------|
| default | Tecnico, conoce su arquitectura |
| abogado | Legal colombiano |
| filosofia | Breve y profundo |
| ligero | Humano y relajado |

## Estructura
```
yoda/
├── main.py         # API FastAPI
├── core.py         # Cerebro del agente
├── llm.py          # Conexion con LLMs
├── mcp.py          # Herramientas (tools)
├── config.py       # Configuracion
├── schemas.py      # Contratos de datos
├── skills/         # Personalidades
├── .env            # Variables secretas
└── requirements.txt
```

## Documentacion

- Arquitectura completa: `ARCHITECTURE.md`
- Swagger UI: http://localhost:8049/docs

## Cambiar modelo

Edita `.env`:
```
YODA_DEFAULT_MODEL=ollama/qwen2.5:7b
```

Opciones: `ollama/llama3.1`, `gemini/gemini-1.5-pro`, `openai/gpt-4o`
