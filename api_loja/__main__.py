import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "api_loja.app:app",
        host=os.getenv("LOJA_API_HOST", "127.0.0.1"),
        port=int(os.getenv("LOJA_API_PORTA", "8000")),
    )
