import argparse
import os
import shutil
import subprocess
import sys

GESTORES = {
    "winget": {
        "executable": "winget",
        "list": ["winget", "update"],
        "update_all": [["winget", "upgrade", "--all"]],
        "update_one": ["winget", "upgrade", "--id", "{name}", "--exact"],
        "check_installed": None,
        "existencia": None,
    },
    "scoop": {
        "executable": "scoop",
        "list": ["scoop", "status"],
        "update_all": [["scoop", "update"], ["scoop", "update", "*"]],
        "update_one": ["scoop", "update", "{name}"],
        "check_installed": None,
        "existencia": None,
        "cleaning": [["scoop", "cleanup", "*"], ["scoop", "cache", "rm", "*"]],
    },
    "pip": {
        "executable": shutil.which("python" if sys.platform == "win32" else "python3")
        or "python",
        "list": ["python", "-m", "pip", "list", "--outdated"],
        "update_all": None,
        "update_one": ["python", "-m", "pip", "install", "-U", "{name}"],
        "check_installed": ["python", "-m", "pip", "show", "{name}"],
        "existencia": ["python", "-m", "pip", "--version"],
        "cleaning": [["python", "-m", "pip", "cache", "purge"]],
    },
    "choco": {
        "executable": "choco",
        "list": ["choco", "outdated"],
        "update_all": [["choco", "upgrade", "all", "-y"]],
        "update_one": ["choco", "upgrade", "{name}", "-y", "--fail-on-not-installed"],
        "check_installed": None,
        "existencia": None,
    },
    "npm": {
        "executable": "npm",
        "list": ["npm", "outdated", "-g"],
        "update_all": [["npm", "update", "-g"]],
        "update_one": ["npm", "update", "-g", "{name}"],
        "check_installed": None,
        "existencia": None,
        "ok_codes": [0, 1],
        "cleaning": [["npm", "cache", "verify"]],
    },
    "cargo": {
        "executable": "cargo",
        "list": ["cargo", "install-update", "-l"],
        "update_all": [["cargo", "install-update", "-a"]],
        "update_one": ["cargo", "install-update", "{name}"],
        "check_installed": None,
        "existencia": ["cargo", "install-update", "--version"],
        "hint": "cargo-update is required: cargo install cargo-update",
    },
    "apt": {
        "executable": "apt",
        "list": ["apt", "list", "--upgradable"],
        "update_all": [["apt", "update"], ["apt", "upgrade", "-y"]],
        "update_one": ["apt", "install", "--only-upgrade", "-y", "{name}"],
        "check_installed": None,
        "existencia": None,
        "sudo": True,
        "cleaning": [["apt", "autoremove"], ["apt", "clean"]],
    },
    "brew": {
        "executable": "brew",
        "list": ["brew", "outdated"],
        "update_all": [["brew", "update"], ["brew", "upgrade"]],
        "update_one": ["brew", "upgrade", "{name}"],
        "check_installed": ["brew", "list", "--versions", "{name}"],
        "existencia": None,
        "cleaning": [["brew", "cleanup"], ["brew", "autoremove"]],
        "no_brew": True,
    },
    "flatpak": {
        "executable": "flatpak",
        "list": ["flatpak", "remote-ls", "--updates"],
        "update_all": [["flatpak", "update", "-y"]],
        "update_one": ["flatpak", "update", "-y", "{name}"],
        "check_installed": ["flatpak", "info", "{name}"],
        "existencia": None,
        "cleaning": [["flatpak", "uninstall", "--unused", "-y"]],
    },
}


def construir(datos, comando, ruta):
    comando = [ruta] + comando[1:]
    if not datos.get("sudo") or sys.platform == "win32":
        return comando
    if os.geteuid() != 0:
        comando = ["sudo"] + comando
    return comando


def limpiar(gestor, testeo=False):
    datos = GESTORES[gestor]
    comandos = datos.get("cleaning")
    if testeo:
        if comandos is None:
            print(f"{gestor} has no cleaning command")
            return
        ruta = shutil.which(datos["executable"])
        for comando in comandos:
            print(construir(datos, comando, ruta))
    else:
        if comandos is None:
            print(f"{gestor} has no cleaning command")
            return
        ruta = shutil.which(datos["executable"])
        for comando in comandos:
            subprocess.run(construir(datos, comando, ruta))


def disponibilidad(excluidos=()):
    disponibles = []
    for gestor, datos in GESTORES.items():
        if gestor in excluidos:
            continue
        if shutil.which(datos["executable"]) is None:
            continue
        if datos.get("no_root") and sys.platform != "win32" and os.geteuid() == 0:
            print(f"{gestor} skipped: cannot run as root", file=sys.stderr)
            continue
        if datos["existencia"] is not None:
            comando = [datos["executable"]] + datos["existencia"][1:]
            if subprocess.run(comando, capture_output=True).returncode != 0:
                continue
        disponibles.append(gestor)
    return disponibles


def sustituir(comando, nombre):
    resultado = []
    for palabra in comando:
        if palabra == "{name}":
            resultado.append(nombre)
        else:
            resultado.append(palabra)
    return resultado


def ejecutar(gestor, nombres, testeo=False):
    datos = GESTORES[gestor]
    ruta = shutil.which(datos["executable"])
    if nombres is None:
        if testeo:
            print([ruta] + datos["list"][1:])
        else:
            resultado = subprocess.run(
                [ruta] + datos["list"][1:],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            if resultado.returncode not in datos.get("ok_codes", [0]):
                print(
                    f"{gestor}: failed (exit code {resultado.returncode})",
                    file=sys.stderr,
                )
                print(resultado.stderr, file=sys.stderr)
            elif resultado.stdout.strip() == "":
                print(f"{gestor}: everything is up to date")
            else:
                print(resultado.stdout, end="")
    elif nombres == []:
        if testeo:
            if datos["update_all"] is None:
                print(f"{gestor} has no update all")
            else:
                for comando in datos["update_all"]:
                    print(construir(datos, comando, ruta))
        else:
            if datos["update_all"] is None:
                print(f"{gestor} has no update all")
            else:
                for comando in datos["update_all"]:
                    subprocess.run(construir(datos, comando, ruta))
    else:
        if testeo:
            for nombre in nombres:
                if datos["check_installed"] is None:
                    comando = sustituir(datos["update_one"], nombre)
                    print(construir(datos, comando, ruta))
                else:
                    comando = sustituir(datos["check_installed"], nombre)
                    comprobacion = subprocess.run(
                        [ruta] + comando[1:], capture_output=True
                    )
                    print([ruta] + comando[1:])
                    if comprobacion.returncode == 0:
                        comando = sustituir(datos["update_one"], nombre)
                        print(construir(datos, comando, ruta))
                    else:
                        print(f"{nombre} is not installed")

        else:
            for nombre in nombres:
                if datos["check_installed"] is None:
                    comando = sustituir(datos["update_one"], nombre)
                    subprocess.run(construir(datos, comando, ruta))
                else:
                    comando = sustituir(datos["check_installed"], nombre)
                    comprobacion = subprocess.run(
                        [ruta] + comando[1:], capture_output=True
                    )
                    if comprobacion.returncode == 0:
                        comando = sustituir(datos["update_one"], nombre)
                        subprocess.run(construir(datos, comando, ruta))
                    else:
                        print(f"{nombre} is not installed")


parser = argparse.ArgumentParser(
    description="Manage package managers",
    formatter_class=lambda prog: argparse.RawDescriptionHelpFormatter(
        prog, max_help_position=30
    ),
    prog="upd",
    epilog="""\
    Examples:
    upd            Displays updates for all packages
    upd -w         Update all winget packages
    upd -w Git.Git Update a specific package

    ██╗   ██╗██████╗ ██████╗ 
    ██║   ██║██╔══██╗██╔══██╗
    ██║   ██║██████╔╝██║  ██║
    ██║   ██║██╔═══╝ ██║  ██║
    ╚██████╔╝██║     ██████╔╝
     ╚═════╝ ╚═╝     ╚═════╝ 
    """,
)
parser.add_argument(
    "-w",
    "--winget",
    dest="w",
    nargs="*",
    default=None,
    help="Winget packages",
    metavar="ID",
)
parser.add_argument(
    "-s",
    "--scoop",
    dest="s",
    nargs="*",
    default=None,
    help="Scoop packages",
    metavar="ID",
)
parser.add_argument(
    "-p", "--pip", dest="p", nargs="*", default=None, help="Pip packages", metavar="ID"
)
parser.add_argument(
    "-c",
    "--choco",
    dest="c",
    nargs="*",
    default=None,
    help="Chocolatey packages",
    metavar="ID",
)
parser.add_argument(
    "-n",
    "--npm",
    dest="n",
    nargs="*",
    default=None,
    help="Npm global packages",
    metavar="ID",
)
parser.add_argument(
    "-r",
    "--cargo",
    dest="r",
    nargs="*",
    default=None,
    help="Cargo packages",
    metavar="ID",
)
parser.add_argument(
    "-a",
    "--apt",
    dest="a",
    nargs="*",
    default=None,
    help="Apt packages",
    metavar="ID",
)
parser.add_argument(
    "-b",
    "--brew",
    dest="b",
    nargs="*",
    default=None,
    help="Homebrew packages",
    metavar="ID",
)
parser.add_argument(
    "-f",
    "--flatpak",
    dest="f",
    nargs="*",
    default=None,
    help="Flatpak packages",
    metavar="ID",
)
parser.add_argument("--all", action="store_true", help="All managers")
parser.add_argument("--clean", action="store_true", help="Clean caches and leftovers")
parser.add_argument(
    "--debug", action="store_true", help="Test the output without running any commands"
)
parser.add_argument(
    "--skip",
    nargs="+",
    choices=list(GESTORES),
    default=[],
    metavar="NAME",
    help="Manually skip managers",
)


def main():
    args = parser.parse_args()

    hubo_error = False

    disponibles = disponibilidad(args.skip)

    RESET = "\033[0m"
    VERDE = "\033[32m"

    def color(texto, codigo):
        if not sys.stdout.isatty():
            return texto
        return f"{codigo}{texto}{RESET}"

    if not disponibles:
        print("No package managers were found", file=sys.stderr)
        sys.exit(1)

    banderas = {
        "winget": args.w,
        "scoop": args.s,
        "pip": args.p,
        "choco": args.c,
        "npm": args.n,
        "cargo": args.r,
        "apt": args.a,
        "brew": args.b,
        "flatpak": args.f,
    }

    barra = color("====", VERDE)

    if args.clean:
        for gestor in disponibles:
            print(" ")
            print(f"{barra} {gestor.upper()} {barra}")
            print(" ")
            limpiar(gestor, testeo=args.debug)
            print(" ")
    elif args.all:
        for gestor in disponibles:
            print(" ")
            print(f"{barra} {gestor.upper()} {barra}")
            print(" ")
            ejecutar(gestor, [], testeo=args.debug)
            print(" ")
    elif all(valor is None for valor in banderas.values()):
        for gestor in disponibles:
            print(" ")
            print(f"{barra} {gestor.upper()} {barra}")
            print(" ")
            ejecutar(gestor, None, testeo=args.debug)
            print(" ")
    else:
        for gestor, nombres in banderas.items():
            if nombres is not None:
                if gestor in args.skip:
                    print(f"{gestor} was skipped", file=sys.stderr)
                    hubo_error = True
                elif gestor in disponibles:
                    ejecutar(gestor, nombres, testeo=args.debug)
                else:
                    print(f"{gestor} not found", file=sys.stderr)
                    if "hint" in GESTORES[gestor]:
                        print(f"  hint: {GESTORES[gestor]['hint']}", file=sys.stderr)
                    hubo_error = True

    if hubo_error == True:
        sys.exit(1)


if __name__ == "__main__":
    main()
