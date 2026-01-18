# ============================================================
# PROYECTO YODA - config.py
# ============================================================
# PROPÓSITO:
#   Carga y centraliza toda la configuración del agente:
#   - Variables de entorno (.env)
#   - Skills desde archivos .md
#   - Configuración MCP desde mcp_config.json
#
# ENTRADAS:
#   - Archivo .env (variables de entorno)
#   - Carpeta skills/ (archivos .md)
#   - Archivo mcp_config.json (configuración de herramientas)
#
# SALIDAS:
#   - Objeto 'settings' con toda la configuración
#   - Función 'load_skill()' para cargar un skill específico
#   - Función 'load_mcp_config()' para cargar config MCP
# ============================================================

import os
import yaml
import json
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from dotenv import load_dotenv

# Cargar variables de entorno desde .env
load_dotenv()


# ------------------------------------------------------------
# RUTAS BASE DEL PROYECTO
# ------------------------------------------------------------

# Obtiene la carpeta donde está este archivo (raíz del proyecto)
BASE_DIR = Path(__file__).parent

# Carpeta donde viven los skills
SKILLS_DIR = BASE_DIR / "skills"

# Archivo de configuración MCP
MCP_CONFIG_FILE = BASE_DIR / "mcp_config.json"


# ------------------------------------------------------------
# CLASE DE CONFIGURACIÓN PRINCIPAL
# ------------------------------------------------------------

@dataclass
class Settings:
    """
    Configuración global del agente YODA.
    
    Los valores se cargan desde variables de entorno.
    Si no existen, se usan valores por defecto.
    """
    
    # --- Modelo de Lenguaje ---
    default_model: str = field(
        default_factory=lambda: os.getenv("YODA_DEFAULT_MODEL", "ollama/llama3")
    )
    
    # --- URL de Ollama (para modelos locales) ---
    ollama_api_base: str = field(
        default_factory=lambda: os.getenv("OLLAMA_API_BASE", "http://localhost:11434")
    )
    
    # --- API Keys (para modelos en la nube) ---
    gemini_api_key: Optional[str] = field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY")
    )
    openai_api_key: Optional[str] = field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY")
    )
    
    # --- Servidor FastAPI ---
    host: str = field(
        default_factory=lambda: os.getenv("YODA_HOST", "0.0.0.0")
    )
    port: int = field(
        default_factory=lambda: int(os.getenv("YODA_PORT", "8000"))
    )
    
    # --- Skill por defecto ---
    default_skill: str = field(
        default_factory=lambda: os.getenv("YODA_DEFAULT_SKILL", "default")
    )
    
    # --- Versión ---
    version: str = "1.0.0"


# Instancia global de configuración (singleton)
settings = Settings()


# ------------------------------------------------------------
# ESTRUCTURA DE UN SKILL
# ------------------------------------------------------------

@dataclass
class Skill:
    """
    Representa un skill cargado desde un archivo .md
    
    Un skill tiene:
    - name: Identificador único
    - description: Qué hace este skill
    - version: Versión del skill
    - mcp_servers: Lista de servidores MCP que necesita
    - system_prompt: El prompt que define la personalidad del agente
    """
    name: str
    description: str
    version: str
    mcp_servers: list[str]
    system_prompt: str


# ------------------------------------------------------------
# FUNCIONES PARA CARGAR SKILLS
# ------------------------------------------------------------

def parse_skill_file(content: str) -> Skill:
    """
    Parsea el contenido de un archivo .md de skill.
    
    El archivo tiene dos partes:
    1. Frontmatter YAML entre '---' (metadatos)
    2. Contenido Markdown (system prompt)
    
    Ejemplo de archivo:
        ---
        name: default
        description: Agente general
        version: 1.0.0
        mcp_servers:
          - filesystem
        ---
        
        # System Prompt
        Eres un asistente útil...
    """
    # Separar frontmatter del contenido
    parts = content.split("---", 2)
    
    if len(parts) < 3:
        # No tiene frontmatter válido, usar valores por defecto
        return Skill(
            name="unknown",
            description="Skill sin metadatos",
            version="0.0.0",
            mcp_servers=[],
            system_prompt=content.strip()
        )
    
    # Parsear YAML del frontmatter
    frontmatter = yaml.safe_load(parts[1])
    
    # El resto es el system prompt
    system_prompt = parts[2].strip()
    
    return Skill(
        name=frontmatter.get("name", "unknown"),
        description=frontmatter.get("description", "Sin descripción"),
        version=frontmatter.get("version", "0.0.0"),
        mcp_servers=frontmatter.get("mcp_servers", []),
        system_prompt=system_prompt
    )


def load_skill(skill_name: str) -> Skill:
    """
    Carga un skill desde la carpeta skills/.
    
    Args:
        skill_name: Nombre del skill (sin extensión .md)
        
    Returns:
        Objeto Skill con toda la información
        
    Raises:
        FileNotFoundError: Si el skill no existe
    """
    skill_path = SKILLS_DIR / f"{skill_name}.md"
    
    if not skill_path.exists():
        raise FileNotFoundError(
            f"Skill '{skill_name}' no encontrado en {SKILLS_DIR}"
        )
    
    content = skill_path.read_text(encoding="utf-8")
    return parse_skill_file(content)


def list_skills() -> list[Skill]:
    """
    Lista todos los skills disponibles en la carpeta skills/.
    
    Returns:
        Lista de objetos Skill
    """
    skills = []
    
    # Buscar todos los archivos .md en la carpeta skills
    for skill_file in SKILLS_DIR.glob("*.md"):
        try:
            content = skill_file.read_text(encoding="utf-8")
            skill = parse_skill_file(content)
            skills.append(skill)
        except Exception as e:
            # Si un skill tiene error, lo saltamos pero avisamos
            print(f"Advertencia: No se pudo cargar {skill_file}: {e}")
    
    return skills


# ------------------------------------------------------------
# FUNCIONES PARA CARGAR CONFIGURACIÓN MCP
# ------------------------------------------------------------

@dataclass
class MCPServerConfig:
    """
    Configuración de un servidor MCP individual.
    
    Ejemplo:
        {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem", "/home/user"],
            "env": {}
        }
    """
    command: str
    args: list[str]
    env: dict = field(default_factory=dict)


def load_mcp_config() -> dict[str, MCPServerConfig]:
    """
    Carga la configuración de servidores MCP desde mcp_config.json.
    
    Returns:
        Diccionario: nombre_servidor -> MCPServerConfig
        
    Si el archivo no existe, devuelve diccionario vacío.
    """
    if not MCP_CONFIG_FILE.exists():
        return {}
    
    try:
        content = MCP_CONFIG_FILE.read_text(encoding="utf-8")
        data = json.loads(content)
        
        servers = {}
        for name, config in data.get("servers", {}).items():
            servers[name] = MCPServerConfig(
                command=config.get("command", ""),
                args=config.get("args", []),
                env=config.get("env", {})
            )
        
        return servers
    
    except Exception as e:
        print(f"Advertencia: Error cargando mcp_config.json: {e}")
        return {}


# ------------------------------------------------------------
# FUNCIÓN DE DIAGNÓSTICO
# ------------------------------------------------------------

def print_config():
    """
    Imprime la configuración actual (útil para debugging).
    """
    print("=" * 50)
    print("CONFIGURACIÓN YODA")
    print("=" * 50)
    print(f"Modelo por defecto: {settings.default_model}")
    print(f"Ollama URL: {settings.ollama_api_base}")
    print(f"Skill por defecto: {settings.default_skill}")
    print(f"Servidor: {settings.host}:{settings.port}")
    print(f"Versión: {settings.version}")
    print("-" * 50)
    print(f"Gemini API Key: {'✓ Configurada' if settings.gemini_api_key else '✗ No configurada'}")
    print(f"OpenAI API Key: {'✓ Configurada' if settings.openai_api_key else '✗ No configurada'}")
    print("=" * 50)


# ------------------------------------------------------------
# PRUEBA RÁPIDA (se ejecuta si corres este archivo directamente)
# ------------------------------------------------------------

if __name__ == "__main__":
    print_config()
    
    print("\nSkills disponibles:")
    for skill in list_skills():
        print(f"  - {skill.name}: {skill.description}")
    
    print("\nServidores MCP configurados:")
    mcp_servers = load_mcp_config()
    if mcp_servers:
        for name, config in mcp_servers.items():
            print(f"  - {name}: {config.command}")
    else:
        print("  (ninguno)")
