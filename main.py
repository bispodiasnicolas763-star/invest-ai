from core.database import initialize
from config.settings import APP_NAME, VERSION, MODE

def main():
    initialize()

    print("=" * 38)
    print(APP_NAME)
    print("Versao:", VERSION)
    print("Modo:", MODE)
    print("Banco de dados: operacional")
    print("Execucao real: DESATIVADA")
    print("=" * 38)
    print("INVEST AI CORE iniciado com sucesso.")

if __name__ == "__main__":
    main()
