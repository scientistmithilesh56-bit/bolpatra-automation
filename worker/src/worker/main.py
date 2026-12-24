import asyncio
import logging
import traceback
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

import httpx
from worker.routers import (
    ai_router,
    db_router,
    operations_router,
    review_router,
)
from worker.routers.operations import close_executor, scheduled_scraper_loop

app = FastAPI()
app.include_router(db_router)
app.include_router(ai_router)
app.include_router(operations_router)
app.include_router(review_router)


@app.on_event("startup")
async def start_operations_scheduler():
    app.state.operations_scheduler = asyncio.create_task(
        scheduled_scraper_loop()
    )


@app.on_event("shutdown")
async def stop_operations_scheduler():
    task = getattr(app.state, "operations_scheduler", None)
    if task is not None:
        task.cancel()
    close_executor()

date = datetime.now().strftime("%Y-%m-%d")
log_dir = Path("/data/logs/backend")
log_dir.mkdir(exist_ok=True, parents=True)

logging.basicConfig(
    filename=(log_dir / f"{date}.log"),
    level=logging.INFO,
    format="%(asctime)s - %(name)s  - %(levelname)s - (%(filename)s:%(lineno)d) - %(message)s",
)
logger = logging.getLogger("backend")

N8N_BASE_URL = "http://n8n:5678"

@app.middleware("http")
async def global_exception_handler(request: Request, call_next):
    """
    This middleware acts as a global safety net. It wraps the entire
    request/response cycle in a try-except block.

    If any unhandled exception occurs, it's caught here, logged,
    and a generic 500 error response is returned, preventing the
    server process from crashing.
    """
    try:
        response = await call_next(request)
        return response

    except Exception as e:
        error_message = f"An unhandled exception occurred: {e}"
        logger.error(error_message, exc_info=True)
        logger.error(f"Traceback: \n{traceback.format_exc()}")
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content=traceback.format_exc(),
        )


# @app.api_route(
#     "/api/v1/{full_path:path}",
#     methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
#     tags=["n8n Proxy"],
# )
# async def proxy_to_n8n(request: Request, full_path: str):
#     """
#     Generic proxy that forwards any unmatched /api/v1/* request to the
#     corresponding n8n webhook endpoint.
#     """
#     n8n_webhook_url = f"{PIPELINE_URL}/webhook/{full_path}"
#     method = request.method
#     headers = dict(request.headers)
#     params = request.query_params
#     content = await request.body()

#     headers.pop("host", None)

#     async with httpx.AsyncClient() as client:
#         try:
#             n8n_response = await client.request(
#                 method=method,
#                 url=n8n_webhook_url,
#                 headers=headers,
#                 params=params,
#                 content=content,
#                 timeout=30.0,
#             )
#         except httpx.RequestError as exc:
#             return Response(
#                 content=f"Error proxying to n8n: {exc}", status_code=502
#             )

#     return Response(
#         content=n8n_response.content,
#         status_code=n8n_response.status_code,
#         headers=dict(n8n_response.headers),
#     )


@app.api_route("/api/v1/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], tags=["n8n Proxy"])
async def proxy_to_n8n(request: Request, full_path: str):
    """
    Generic proxy that forwards any unmatched /api/v1/* request to the
    corresponding n8n webhook endpoint.
    """
    n8n_webhook_url = f"{N8N_BASE_URL}/webhook/{full_path}"
    method = request.method
    headers = dict(request.headers)
    params = request.query_params
    content = await request.body()

    headers.pop("host", None)

    async with httpx.AsyncClient() as client:
        try:
            n8n_response = await client.request(
                method=method,
                url=n8n_webhook_url,
                headers=headers,
                params=params,
                content=content,
                timeout=30.0,
            )
        except httpx.RequestError as exc:
            return Response(content=f"Error proxying to n8n: {exc}", status_code=502)

    # --- START: MODIFIED SECTION ---

    # Get the headers from n8n's response
    proxy_headers = dict(n8n_response.headers)

    # Headers that control how the content is encoded and sized.
    # Since httpx has already decompressed the content for us, we MUST
    # remove these headers to avoid a content decoding error in the final client.
    proxy_headers.pop("content-encoding", None)
    proxy_headers.pop("content-length", None)
    proxy_headers.pop("transfer-encoding", None)
    
    # Create the final response using the decompressed content and cleaned headers.
    # FastAPI/Starlette will automatically set the correct Content-Length.
    response = Response(
        content=n8n_response.content,
        status_code=n8n_response.status_code,
        headers=proxy_headers, # Use the cleaned headers
    )
    
    # --- END: MODIFIED SECTION ---

    return response


@app.get("/")
def root():
    return "Hello From Worker"
