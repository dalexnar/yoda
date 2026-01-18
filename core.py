# ============================================================
# PROYECTO YODA - core.py
# ============================================================
# PROPÓSITO:
#   Clase principal del agente YODA.
#   Orquesta el flujo completo:
#   1. Carga el skill (system prompt)
#   2. Envía mensajes al LLM
#   3. Si el LLM pide usar herramientas, las ejecuta
#   4. Devuelve la respuesta final con métricas
#
# ENTRADAS:
#   - messages: Lista de mensajes de la conversación
#   - skill: Nombre del skill a usar
#   - model: Modelo LLM a usar
#
# SALIDAS:
#   - AgentResponse: Respuesta completa con métricas
# ============================================================

import time
import json
import re
from dataclasses import dataclass, field
from typing import Optional

from config import settings, load_skill, Skill
from llm import completion, LLMResponse, ToolCall
from mcp import MCPClient, ToolResult


@dataclass
class AgentResponse:
    """Respuesta completa del agente."""
    response: str
    tool_calls: list[dict] = field(default_factory=list)
    model_used: str = ""
    skill_used: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    elapsed_ms: int = 0


class Agent:
    """
    Agente YODA - Unidad de procesamiento inteligente.
    El agente es STATELESS: no guarda conversaciones.
    """
    
    def __init__(self):
        self.mcp_client = MCPClient()
        self.current_skill: Optional[Skill] = None
    
    async def run(
        self,
        messages: list[dict],
        skill: Optional[str] = None,
        model: Optional[str] = None,
        max_tool_iterations: int = 5
    ) -> AgentResponse:
        """Ejecuta el agente con los mensajes dados."""
        start_time = time.time()
        
        skill_name = skill or settings.default_skill
        model_name = model or settings.default_model
        
        total_input_tokens = 0
        total_output_tokens = 0
        all_tool_calls = []
        
        # Cargar Skill
        try:
            self.current_skill = load_skill(skill_name)
        except FileNotFoundError:
            return AgentResponse(
                response=f"Error: Skill '{skill_name}' no encontrado.",
                model_used=model_name,
                skill_used=skill_name,
                elapsed_ms=int((time.time() - start_time) * 1000)
            )
        
        # Inicializar MCP
        await self.mcp_client.initialize(self.current_skill.mcp_servers)
        tools = self.mcp_client.get_tools_for_llm()

        # Lista de tools validas (las que realmente entrega MCP al LLM)
        allowed_tools = set()
        if tools:
            for t in tools:
                fn = (t.get("function") or {})
                name = fn.get("name")
                if name:
                    allowed_tools.add(name)
        
        # Preparar mensajes con system prompt
        full_messages = [
            {"role": "system", "content": self.current_skill.system_prompt}
        ] + messages

        # Texto del usuario (para atajos simples como "título")
        user_text = " ".join(
            [(m.get("content") or "") for m in messages if m.get("role") == "user"]
        ).lower()

        # Tools solo si el usuario las pide explícitamente
        wants_tools = any(
            k in user_text for k in [
                "fetch_url", "read_file", "write_file", "list_directory",
                "usa fetch_url", "usa read_file", "usa write_file", "usa list_directory",
                "use fetch_url", "use read_file", "use write_file", "use list_directory"
            ]
        )

        # Anti-loop: no repetir la misma tool con los mismos argumentos
        seen_calls = set()
        
        # Loop de ejecución
        iteration = 0
        final_response = ""
        
        while iteration < max_tool_iterations:
            iteration += 1
            
            try:
                llm_response = await completion(
                    messages=full_messages,
                    model=model_name,
                    tools=(tools if (tools and wants_tools) else None)
                )
            except Exception as e:
                return AgentResponse(
                    response=f"Error al comunicarse con el modelo: {str(e)}",
                    tool_calls=all_tool_calls,
                    model_used=model_name,
                    skill_used=skill_name,
                    elapsed_ms=int((time.time() - start_time) * 1000)
                )
            
            total_input_tokens += llm_response.input_tokens
            total_output_tokens += llm_response.output_tokens
            
            # Si no hay tool_calls, tenemos la respuesta final
            if not llm_response.tool_calls:
                final_response = llm_response.content or ""
                break
            
            # Agregar respuesta del asistente con tool_calls
            assistant_message = {
                "role": "assistant",
                "content": llm_response.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments)
                        }
                    }
                    for tc in llm_response.tool_calls
                ]
            }
            full_messages.append(assistant_message)
            
            # Ejecutar cada herramienta
            tool_errors = 0
            for tool_call in llm_response.tool_calls:
                # Bloqueo de tools inventadas (no están en allowed_tools)
                if allowed_tools and tool_call.name not in allowed_tools:
                    tool_errors += 1
                    all_tool_calls.append({
                        "tool_name": tool_call.name,
                        "tool_input": tool_call.arguments,
                        "tool_output": f"Herramienta '{tool_call.name}' no permitida",
                        "success": False
                    })
                    tool_message = {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": f"ERROR: Tool '{tool_call.name}' no existe/no está permitida. Tools validas: {', '.join(sorted(list(allowed_tools)))}. Responde sin usar herramientas."
                    }
                    full_messages.append(tool_message)
                    continue

                # Anti-loop: si repite la misma tool con mismos argumentos, forzar respuesta
                call_sig = (tool_call.name, json.dumps(tool_call.arguments, sort_keys=True))
                if call_sig in seen_calls:
                    tool_errors += 1
                    full_messages.append({
                        "role": "user",
                        "content": "PARA. Ya ejecutaste esa herramienta con esos mismos argumentos. Responde ahora usando la informacion ya obtenida."
                    })
                    continue
                seen_calls.add(call_sig)

                result = await self.mcp_client.execute_tool(
                    tool_call.name,
                    tool_call.arguments
                )
                
                # Registrar para métricas
                all_tool_calls.append({
                    "tool_name": tool_call.name,
                    "tool_input": tool_call.arguments,
                    "tool_output": result.output if result.success else result.error,
                    "success": result.success
                })

                # Atajo: si el usuario pidió el título y fetch_url devolvió HTML, responder directo
                if (
                    tool_call.name == "fetch_url"
                    and result.success
                    and ("titulo" in user_text or "título" in user_text or "title" in user_text)
                ):
                    html = result.output or ""
                    m = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
                    title = m.group(1).strip() if m else "(no se encontró <title>)"
                    final_response = title
                    break

                # Atajo: si el usuario pidió listar un directorio y list_directory devolvió algo, responder directo
                if (
                    tool_call.name == "list_directory"
                    and result.success
                    and ("list_directory" in user_text or "listar" in user_text or "list" in user_text)
                ):
                    final_response = result.output or ""
                    break
                
                # Si la tool no existe, informar al modelo
                if not result.success and "no encontrada" in (result.error or ""):
                    tool_errors += 1
                    tool_message = {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": f"ERROR: '{tool_call.name}' no existe. Tools validas: fetch_url, read_file, write_file, list_directory. Responde con la info que ya tienes."
                    }
                else:
                    tool_message = {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result.output if result.success else f"Error: {result.error}"
                    }
                full_messages.append(tool_message)

            # Si ya armamos respuesta por atajo, salir del loop principal
            if final_response:
                break
            
            # Si hay muchos errores, forzar respuesta
            if tool_errors >= 2:
                full_messages.append({
                    "role": "user",
                    "content": "PARA. No intentes mas herramientas. Responde ahora con la informacion que ya obtuviste."
                })
        
        if not final_response and iteration >= max_tool_iterations:
            final_response = "Se alcanzo el limite de iteraciones de herramientas."
        
        elapsed_ms = int((time.time() - start_time) * 1000)
        
        return AgentResponse(
            response=final_response,
            tool_calls=all_tool_calls,
            model_used=model_name,
            skill_used=skill_name,
            input_tokens=total_input_tokens,
            output_tokens=total_output_tokens,
            elapsed_ms=elapsed_ms
        )


if __name__ == "__main__":
    import asyncio
    
    async def test():
        print("=" * 50)
        print("PRUEBA DEL AGENTE YODA")
        print("=" * 50)
        agent = Agent()
        response = await agent.run(
            messages=[{"role": "user", "content": "Hola, quien eres?"}]
        )
        print(f"Respuesta: {response.response}")
        print(f"Modelo: {response.model_used}")
        print(f"Tiempo: {response.elapsed_ms}ms")
    
    asyncio.run(test())
