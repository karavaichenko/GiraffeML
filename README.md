## GiraffeMl
### A system for detecting giraffes in video: counting entities in each frame, video statistics.

### How to start:

You need redis, postgresql, and python installed.
Create DB and put URL to .env file

```shell
redis-server --port 6380
```
```shell
uvicorn app.main:app
```
```shell
celery -A app.celery_app worker --loglevel=info --pool=solo --concurrency=1 --hostname=worker1@localhost
```