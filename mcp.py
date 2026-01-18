# ============================================================
# PROYECTO YODA - mcp.py
# ============================================================
# PROPÓSITO:
#   Cliente MCP (Model Context Protocol) simplificado.
#   Permite al agente descubrir y ejecutar herramientas
#   desde servidores MCP externos.
#
# NOTA IMPORTANTE:
#   Esta es una implementación SIMPLIFICADA para V1.
#   Los servidores MCP reales usan stdio/subprocess.
#   Esta versión prepara la estructura para integración futura.
#
# ENTRADAS:
#   - mcp_config.json: Configuración de servidores disponibles
#   - Skill: Define qué servidores necesita el agente
#
# SALIDAS:
#   - Lista de herramientas disponibles (tools)
#   - Resultados de ejecución de herramientas
# ============================================================

import json
import asyncio
import subprocess
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

from config import load_mcp_config, MCPServerConfig


@dataclass
class Tool:
    """
    Representa una herramienta disponible desde un servidor MCP.
    """
    name: str
    description: str
    input_schema: dict
    server: str


@dataclass
class ToolResult:
    """
    Resultado de ejecutar una herramienta.
    """
    tool_name: str
    success: bool
    output: str
    error: Optional[str] = None


class MCPClient:
    """
    Cliente para interactuar con servidores MCP.
    """
    
    def __init__(self):
        self.server_configs: dict[str, MCPServerConfig] = {}
        self.tools: dict[str, Tool] = {}
        self.active_servers: list[str] = []
    
    async def initialize(self, required_servers: list[str]) -> None:
        """Inicializa el cliente cargando los servidores requeridos."""
        self.server_configs = load_mcp_config()
        
        for server_name in required_servers:
            if server_name in self.server_configs:
                self.active_servers.append(server_name)
                await self._register_server_tools(server_name)
            else:
                print(f"Advertencia: Servidor MCP '{server_name}' no está configurado")
    
    async def _register_server_tools(self, server_name: str) -> None:
        """Registra las herramientas de un servidor MCP."""
        predefined_tools = {
            "filesystem": [
                Tool(
                    name="read_file",
                    description="Lee el contenido de un archivo de texto",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Ruta absoluta del archivo a leer"
                            }
                        },
                        "required": ["path"]
                    },
                    server="filesystem"
                ),
                Tool(
                    name="write_file",
                    description="Escribe contenido en un archivo",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Ruta absoluta del archivo"
                            },
                            "content": {
                                "type": "string",
                                "description": "Contenido a escribir"
                            }
                        },
                        "required": ["path", "content"]
                    },
                    server="filesystem"
                ),
                Tool(
                    name="list_directory",
                    description="Lista archivos y carpetas en un directorio",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Ruta del directorio"
                            }
                        },
                        "required": ["path"]
                    },
                    server="filesystem"
                )
            ],
            "fetch": [
                Tool(
                    name="fetch_url",
                    description="Obtiene el contenido de una URL",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "url": {
                                "type": "string",
                                "description": "URL a obtener"
                            }
                        },
                        "required": ["url"]
                    },
                    server="fetch"
                )
            ]
        }
        
        if server_name in predefined_tools:
            for tool in predefined_tools[server_name]:
                self.tools[tool.name] = tool
    
    def get_tools(self) -> list[Tool]:
        """Devuelve todas las herramientas disponibles."""
        return list(self.tools.values())
    
    def get_tools_for_llm(self) -> list[dict]:
        """Devuelve las herramientas en formato OpenAI/LiteLLM."""
        formatted = []
        for tool in self.tools.values():
            formatted.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema
                }
            })
        return formatted
    
    async def execute_tool(self, tool_name: str, arguments: dict) -> ToolResult:
        """Ejecuta una herramienta con los argumentos dados."""
        if tool_name not in self.tools:
            return ToolResult(
                tool_name=tool_name,
                success=False,
                output="",
                error=f"Herramienta '{tool_name}' no encontrada"
            )
        
        try:
            if tool_name == "read_file":
                output = await self._execute_read_file(arguments)
            elif tool_name == "write_file":
                output = await self._execute_write_file(arguments)
            elif tool_name == "list_directory":
                output = await self._execute_list_directory(arguments)
            elif tool_name == "fetch_url":
                output = await self._execute_fetch_url(arguments)
            else:
                return ToolResult(
                    tool_name=tool_name,
                    success=False,
                    output="",
                    error=f"Herramienta '{tool_name}' no implementada"
                )
            
            return ToolResult(
                tool_name=tool_name,
                success=True,
                output=output,
                error=None
            )
            
        except Exception as e:
            return ToolResult(
                tool_name=tool_name,
                success=False,
                output="",
                error=str(e)
            )
    
    async def _execute_read_file(self, args: dict) -> str:
        """Lee un archivo y devuelve su contenido."""
        path = Path(args["path"])
        if not path.exists():
            raise FileNotFoundError(f"Archivo no encontrado: {path}")
        if not path.is_file():
            raise ValueError(f"La ruta no es un archivo: {path}")
        return path.read_text(encoding="utf-8")
    
    async def _execute_write_file(self, args: dict) -> str:
        """Escribe contenido en un archivo."""
        path = Path(args["path"])
        content = args["content"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"Archivo escrito exitosamente: {path}"
    
    async def _execute_list_directory(self, args: dict) -> str:
        """Lista el contenido de un directorio."""
        path = Path(args["path"])
        if not path.exists():
            raise FileNotFoundError(f"Directorio no encontrado: {path}")
        if not path.is_dir():
            raise ValueError(f"La ruta no es un directorio: {path}")
        items = []
        for item in sorted(path.iterdir()):
            prefix = "[DIR] " if item.is_dir() else "[FILE]"
            items.append(f"{prefix} {item.name}")
        return "\n".join(items) if items else "(directorio vacío)"
    
    async def _execute_fetch_url(self, args: dict) -> str:
        """Obtiene el contenido de una URL."""
        import httpx
        url = args["url"]
        async with httpx.AsyncClient() as client:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            return response.text[:5000]


if __name__ == "__main__":
    async def test():
        print("Probando cliente MCP...")
        print("-" * 40)
        client = MCPClient()
        await client.initialize(["filesystem"])
        tools = client.get_tools()
        print(f"Herramientas disponibles: {len(tools)}")
        for tool in tools:
            print(f"  - {tool.name}: {tool.description}")
        print("-" * 40)
        print("\nProbando list_directory en /home:")
        result = await client.execute_tool("list_directory", {"path": "/home"})
        if result.success:
            print(f"Exito:\n{result.output}")
        else:
            print(f"Error: {result.error}")
    
    asyncio.run(test())
