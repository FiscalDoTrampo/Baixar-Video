# Deploy no Render com GitHub

## Estrutura obrigatória na raiz do repositório

```text
app.py
requirements.txt
Dockerfile
services/
utils/
downloads/.gitkeep
.gitignore
.dockerignore
```

## O que não deve ir para o GitHub

Não envie:

```text
.venv/
__pycache__/
downloads/*.mp4
*.pyc
```

Esses arquivos são locais, pesados ou gerados em execução.

## Configuração no Render

1. Clique em **Novo > Serviços Web**.
2. Conecte o GitHub.
3. Escolha o repositório.
4. Em ambiente/runtime, selecione **Docker**.
5. Branch: `main`.
6. Root Directory: deixe vazio se o `app.py` e o `Dockerfile` estiverem na raiz.
7. Build Command: deixe vazio.
8. Start Command: deixe vazio. O comando já está no Dockerfile.

O Dockerfile usa a variável `$PORT` fornecida pelo Render:

```bash
streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8501}
```

## Depois do deploy

O Render faz novo deploy automaticamente sempre que houver `git push` na branch configurada, se o Auto Deploy estiver ativo.
