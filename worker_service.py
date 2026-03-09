import asyncio
import os
import re
from pathlib import Path
from dotenv import load_dotenv
from telethon import TelegramClient
from shared.database import get_db

load_dotenv()

API_ID = int(os.getenv("TG_API_ID"))
API_HASH = os.getenv("TG_API_HASH")
MAX_WORKERS = int(os.getenv("MAX_WORKERS", 4))

client = TelegramClient("session", API_ID, API_HASH)


def parse_link(link):
    m = re.search(r"t\.me/c/(\d+)/(\d+)/(\d+)", link)
    if m:
        return int("-100" + m.group(1)), int(m.group(2))

    m = re.search(r"t\.me/([^/]+)/(\d+)/(\d+)", link)
    if m:
        return m.group(1), int(m.group(2))

    raise ValueError("Link inválido")


# ================= INDEXADO =================

async def index_job(db, job):

    job_id, name, link, folder, status, *_ = job

    chat, thread = parse_link(link)

    print(f"🔎 Indexando {name}...")

    async for msg in client.iter_messages(chat, reply_to=thread):

        if not msg.media:
            continue

        filename = msg.file.name or f"msg_{msg.id}"
        size = msg.file.size or 0

        db.execute("""
        INSERT OR IGNORE INTO files
        (job_id,message_id,filename,size,status)
        VALUES(?,?,?,?, 'queued')
        """,(job_id,msg.id,filename,size))

    db.execute(
        "UPDATE jobs SET status='indexed' WHERE id=?",
        (job_id,)
    )

    db.commit()

    print(f"✅ Indexado completo {name}")


# ================= WORKER =================

async def download_worker(db):

    while True:

        file = db.execute("""
        SELECT id,job_id,message_id,filename
        FROM files
        WHERE status='queued'
        LIMIT 1
        """).fetchone()

        if not file:
            await asyncio.sleep(2)
            continue

        file_id, job_id, message_id, filename = file

        job = db.execute(
            "SELECT folder,link FROM jobs WHERE id=?",
            (job_id,)
        ).fetchone()

        folder, link = job
        chat, thread = parse_link(link)

        msg = await client.get_messages(chat, ids=message_id)

        Path(folder).mkdir(parents=True, exist_ok=True)

        def progress(current,total):
            pct=(current/total)*100 if total else 0

            db.execute("""
            UPDATE files
            SET downloaded=?,progress=?,status='downloading'
            WHERE id=?
            """,(current,pct,file_id))
            db.commit()

        await client.download_media(
            msg,
            file=f"{folder}/{filename}",
            progress_callback=progress
        )

        db.execute(
            "UPDATE files SET status='done',progress=100 WHERE id=?",
            (file_id,)
        )
        db.commit()


# ================= MAIN =================

async def main():

    db=get_db()
    await client.start()

    print("🚀 Worker iniciado")

    while True:

        jobs=db.execute("SELECT * FROM jobs").fetchall()

        for job in jobs:

            if job[4]=="queued":
                await index_job(db,job)

        await asyncio.sleep(3)

        workers=[
            asyncio.create_task(download_worker(db))
            for _ in range(MAX_WORKERS)
        ]

        await asyncio.sleep(1)


asyncio.run(main())