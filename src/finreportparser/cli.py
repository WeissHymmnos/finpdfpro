import typer

app = typer.Typer(name="finreportparser", help="Local Chinese financial report PDF parser")

@app.callback()
def cli_callback():
    pass

def main() -> None:
    app()

if __name__ == "__main__":
    app()
