# Deploy guide

The app is one Docker image: FastAPI serves the API and the frontend, and `/health` is the health check. It needs two external pieces:

1. **Groq API key** (`GROQ_API_KEY`).
2. **Hindsight memory**, either Hindsight Cloud (`HINDSIGHT_BASE_URL` plus `HINDSIGHT_API_KEY`) or a Hindsight server you host yourself (see the Hindsight service below).

Do not deploy with real customer data. The app has no login.

---

## Option A: Render (recommended, uses `render.yaml`)

1. Push the repository to GitHub.
2. In Render, choose **New → Blueprint** and select the repo. Render reads `render.yaml` and creates a `deal-intel` web service that builds the `Dockerfile`.
3. When prompted, set the secret values:
   - `GROQ_API_KEY`: your Groq key
   - `HINDSIGHT_BASE_URL`: your Hindsight Cloud URL, or the URL of the Hindsight service from step 6
   - `HINDSIGHT_API_KEY`: only if you use Hindsight Cloud or enable auth on your server
4. Deploy. Health check path is `/health`.
5. Open the public URL Render gives you, then load the seed history (step 7).
6. *(Self-hosted Hindsight only)* Create a second Render service from the image `images.hindsight.ai/hindsight:latest` with port 8888 and these env vars: `HINDSIGHT_API_LLM_PROVIDER=groq` and `HINDSIGHT_API_LLM_API_KEY=<your Groq key>`. Set the app's `HINDSIGHT_BASE_URL` to its internal or public URL. Memory is stored in the container, so attach a persistent disk or use Hindsight Cloud for data that must survive restarts.
7. Seed the demo data once. Render's **Shell** tab for the web service:
   ```bash
   python -m scripts.seed_history --reset
   ```

## Option B: Railway

1. In Railway, choose **New Project → Deploy from GitHub repo** and select the repo. Railway detects the `Dockerfile`.
2. Under **Variables**, set `GROQ_API_KEY`, `HINDSIGHT_BASE_URL`, and `HINDSIGHT_API_KEY` as above. Railway injects `PORT`, which the Dockerfile uses.
3. Under **Settings → Networking**, generate a public domain.
4. Health check path: `/health`.
5. Seed the data with Railway's shell or `railway run`:
   ```bash
   railway run python -m scripts.seed_history --reset
   ```

## Option C: any Docker host

```bash
docker build -t deal-intel .
docker run -p 8000:8000 --env-file .env deal-intel
```

Then open http://localhost:8000.

---

## Verify a deployment

```bash
curl https://<your-url>/health
# {"status":"ok","groq_key_configured":true,"hindsight_key_configured":false,...}

curl -X POST https://<your-url>/api/chat -H 'Content-Type: application/json' \
  -d '{"account_id":"northwind-freight","message":"What should I prepare for Marcus?","use_memory":true}'
```

A successful chat response contains `recalled` items and a `retained` object. A `warnings` entry that begins with "Memory recall unavailable" means the app cannot reach Hindsight. Check `HINDSIGHT_BASE_URL` and the Hindsight service logs.

## Operational notes

- The container runs as root with a single uvicorn worker. This is fine for a demo. For more traffic, add workers and a proper process manager.
- Groq and Hindsight calls have timeouts (`LLM_TIMEOUT`, `HINDSIGHT_TIMEOUT`). A slow dependency returns an error to the UI instead of hanging.
- Rotate keys by changing the environment variables and redeploying. Nothing is written into the image.
