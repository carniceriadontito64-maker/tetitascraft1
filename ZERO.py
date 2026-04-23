import subprocess
import time
import os
import json
import threading
import zipfile
import signal
import sys
import shutil
from datetime import datetime

# ------------------------------------
#       DEPENDENCIAS
# ------------------------------------
def ensure_package(package):
    try:
        __import__(package)
        return True
    except ImportError:
        print(f"📦 Instalando {package}...")
        try:
            subprocess.check_call([sys.executable, '-m', 'pip', 'install', package, '-q'])
            return True
        except:
            return False

ensure_package('requests')
import requests

# ------------------------------------
#       UI MEJORADA
# ------------------------------------
class UI:
    RESET = '\033[0m'
    BOLD = '\033[1m'
    DIM = '\033[2m'
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    
    @staticmethod
    def box(content, width=52):
        lines = content.split('\n')
        result = [f"{UI.CYAN}╔{'═' * width}╗{UI.RESET}"]
        for line in lines:
            # Calcular padding considerando caracteres especiales/emojis aproximadamente
            visible_len = len(line.replace(UI.RESET, '').replace(UI.BOLD, '').replace(UI.DIM, '').replace(UI.RED, '').replace(UI.GREEN, '').replace(UI.YELLOW, '').replace(UI.BLUE, '').replace(UI.MAGENTA, '').replace(UI.CYAN, '').replace(UI.WHITE, ''))
            padding = max(0, width - visible_len)
            result.append(f"{UI.CYAN}║{UI.RESET} {line}{' ' * padding} {UI.CYAN}║{UI.RESET}")
        result.append(f"{UI.CYAN}╚{'═' * width}╝{UI.RESET}")
        return '\n'.join(result)
    
    @staticmethod
    def success(msg): print(f"{UI.GREEN}✔ {msg}{UI.RESET}")
    @staticmethod
    def error(msg): print(f"{UI.RED}✖ {msg}{UI.RESET}")
    @staticmethod
    def warning(msg): print(f"{UI.YELLOW}⚠ {msg}{UI.RESET}")
    @staticmethod
    def info(msg): print(f"{UI.BLUE}ℹ {msg}{UI.RESET}")

# ------------------------------------
#       CONFIGURACIÓN GLOBAL ÚNICA
# ------------------------------------
class Config:
    _instance = None
    FILE = "zero_config.json"
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance
    
    def _load(self):
        self.data = {
            "version": "",
            "type": "paper",
            "ram_min": "2G",
            "ram_max": "4G",
            "auto_backup": True,
            "auto_restart": True
        }
        if os.path.exists(self.FILE):
            try:
                with open(self.FILE, 'r') as f:
                    self.data.update(json.load(f))
            except:
                pass
    
    def save(self):
        with open(self.FILE, 'w') as f:
            json.dump(self.data, f, indent=2)
    
    def get(self, key, default=None):
        return self.data.get(key, default)
    
    def set(self, key, value):
        self.data[key] = value
        self.save()
    
    def is_valid(self):
        """Verifica si hay configuración válida"""
        v = self.get('version', '')
        return v and v.strip() != ""

# ------------------------------------
#       DESCARGADOR
# ------------------------------------
class ServerDownloader:
    @staticmethod
    def get_versions(server_type):
        try:
            if server_type == "paper":
                r = requests.get("https://api.papermc.io/v2/projects/paper")
                return sorted(r.json()['versions'], reverse=True)[:15]
            elif server_type == "fabric":
                r = requests.get("https://meta.fabricmc.net/v2/versions/game")
                return [v['version'] for v in r.json() if v['stable']][:15]
            elif server_type == "vanilla":
                r = requests.get("https://piston-meta.mojang.com/mc/game/version_manifest.json")
                return [v['id'] for v in r.json()['versions'][:30]]
        except:
            return []
    
    @staticmethod
    def download(server_type, version, filename="server.jar"):
        try:
            if server_type == "paper":
                build_url = f"https://api.papermc.io/v2/projects/paper/versions/{version}"
                builds = requests.get(build_url).json()['builds']
                if not builds:
                    return False
                build = builds[-1]
                url = f"https://api.papermc.io/v2/projects/paper/versions/{version}/builds/{build}/downloads/paper-{version}-{build}.jar"
            
            elif server_type == "fabric":
                loader = requests.get("https://meta.fabricmc.net/v2/versions/loader").json()[0]['version']
                url = f"https://meta.fabricmc.net/v2/versions/loader/{version}/{loader}/server/jar"
            
            elif server_type == "vanilla":
                manifest = requests.get("https://piston-meta.mojang.com/mc/game/version_manifest.json").json()
                url = None
                for v in manifest['versions']:
                    if v['id'] == version:
                        pkg = requests.get(v['url']).json()
                        url = pkg['downloads']['server']['url']
                        break
            
            if not url:
                return False
            
            UI.info(f"Descargando {server_type} {version}...")
            r = requests.get(url)
            with open(filename, 'wb') as f:
                f.write(r.content)
            return True
            
        except Exception as e:
            UI.error(f"Error: {e}")
            return False

# ------------------------------------
#       GESTOR DEL SERVIDOR
# ------------------------------------
class ServerManager:
    def __init__(self):
        self.config = Config()  # Singleton
        self.process = None
    
    def start(self):
        # RELOAD para asegurar datos actualizados
        self.config._load()
        
        if not self.config.is_valid():
            UI.error("No hay versión configurada")
            UI.info("Ve a 'Cambiar Versión/Tipo' primero (opción 2)")
            return False
        
        version = self.config.get('version')
        server_type = self.config.get('type')
        
        if not os.path.exists("server.jar"):
            UI.info("Descargando servidor...")
            if not ServerDownloader.download(server_type, version):
                UI.error("No se pudo descargar")
                return False
        
        # Archivos necesarios
        if not os.path.exists("eula.txt"):
            with open("eula.txt", "w") as f:
                f.write("eula=true\n")
        
        # Args Java
        args = [
            f"-Xms{self.config.get('ram_min')}",
            f"-Xmx{self.config.get('ram_max')}",
            "-XX:+UseG1GC",
            "-jar", "server.jar", "nogui"
        ]
        
        UI.success(f"Iniciando {server_type} {version}")
        self.process = subprocess.Popen(
            ["java"] + args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        
        threading.Thread(target=self._read_output, daemon=True).start()
        
        while True:
            try:
                cmd = input()
                if self.process.poll() is None:
                    self.process.stdin.write(cmd + "\n")
                    self.process.stdin.flush()
                    if cmd == "stop":
                        break
            except EOFError:
                break
        
        self.process.wait()
        return True
    
    def _read_output(self):
        while self.process and self.process.poll() is None:
            try:
                line = self.process.stdout.readline()
                if line:
                    print(line, end='')
            except:
                break

# ------------------------------------
#       MENÚ PRINCIPAL
# ------------------------------------
def main():
    config = Config()
    manager = ServerManager()
    
    while True:
        os.system('clear' if os.name != 'nt' else 'cls')
        
        # Recargar config siempre
        config._load()
        
        version_str = f"{config.get('type').upper()} {config.get('version')}" if config.is_valid() else "No configurado"
        status = "✅ Configurado" if config.is_valid() else "❌ Falta configurar"
        
        header = f"""  🎮  ZERO.PY - Server Manager
  {status}
  
  📦 {version_str}
  💾 RAM: {config.get('ram_min')} - {config.get('ram_max')}
  🔄 Auto-restart: {'Sí' if config.get('auto_restart') else 'No'}"""
        
        print(UI.box(header))
        print()
        
        options = [
            ("1", "Iniciar Servidor", UI.GREEN),
            ("2", "Cambiar Versión/Tipo", UI.CYAN),
            ("3", "Configurar RAM", UI.YELLOW),
            ("0", "Salir", UI.RED)
        ]
        
        for num, text, color in options:
            print(f"  {color}{num}.{UI.RESET} {text}")
        print()
        
        choice = input(f"{UI.MAGENTA}➤ Selecciona: {UI.RESET}").strip()
        
        if choice == "1":
            manager.start()
            input("\nPresiona Enter...")
            
        elif choice == "2":
            print(f"{UI.CYAN}Tipos: paper, fabric, vanilla{UI.RESET}")
            t = input("Tipo (default paper): ").strip() or "paper"
            config.set('type', t)
            
            versions = ServerDownloader.get_versions(t)
            if versions:
                print(f"\n{UI.YELLOW}Versiones disponibles:{UI.RESET}")
                for i, v in enumerate(versions[:10], 1):
                    print(f"  {i}. {v}")
                try:
                    idx = int(input("Número: ")) - 1
                    if 0 <= idx < len(versions):
                        config.set('version', versions[idx])
                        # Borrar jar viejo para forzar reinstalación
                        if os.path.exists("server.jar"):
                            os.remove("server.jar")
                        UI.success(f"Configurado: {t} {versions[idx]}")
                except:
                    pass
            time.sleep(1)
            
        elif choice == "3":
            print("Presets: 1) 2G-4G  2) 4G-8G  3) Personalizado")
            p = input("Opción: ")
            if p == "1":
                config.set('ram_min', "2G")
                config.set('ram_max', "4G")
            elif p == "2":
                config.set('ram_min', "4G")
                config.set('ram_max', "8G")
            elif p == "3":
                config.set('ram_min', input("Mínimo (ej: 2G): "))
                config.set('ram_max', input("Máximo (ej: 4G): "))
                
        elif choice == "0":
            break

if __name__ == "__main__":
    main()