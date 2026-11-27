from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Dataset, SourceReference
from ..schemas import DatasetDetail, DatasetOut, ImportResult, SourceRowOut
from ..security import require_admin, require_reader
from ..services.ingestion import IngestionError
from ..services.pipeline import run_import

router = APIRouter(prefix="/api", tags=["datasets"])


@router.post("/datasets/import", response_model=ImportResult, status_code=201,
             summary="Upload a CSV: validate, load facts, recompute KPIs and alerts (idempotent by file hash)")
async def import_dataset(file: UploadFile = File(...), kind: str = Form(...), name: str | None = Form(None),
                         source_timezone: str | None = Form(None), session: Session = Depends(get_session),
                         settings: Settings = Depends(get_settings), _: str = Depends(require_admin)):
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(413, f"File exceeds {settings.max_upload_bytes} bytes")
    filename = (file.filename or "upload.csv").replace("/", "_").replace("\\", "_")
    if not filename.lower().endswith(".csv"):
        raise HTTPException(415, "Only .csv files are accepted")
    try:
        ds, created, stats = run_import(session, settings, content=content, kind=kind, filename=filename,
                                        name=name, source_timezone=source_timezone)
    except IngestionError as exc:
        session.rollback()
        raise HTTPException(422, str(exc)) from exc
    return {"dataset": DatasetDetail.model_validate(ds), "created": created, "pipeline": stats}


@router.get("/datasets", response_model=list[DatasetOut])
def list_datasets(session: Session = Depends(get_session), _: str = Depends(require_reader)):
    return session.scalars(select(Dataset).order_by(Dataset.imported_at.desc())).all()


@router.get("/datasets/{dataset_id}", response_model=DatasetDetail)
def get_dataset(dataset_id: str, session: Session = Depends(get_session), _: str = Depends(require_reader)):
    ds = session.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(404, "Dataset not found")
    return ds


@router.get("/datasets/{dataset_id}/rows", summary="Raw source rows with validation outcome (paginated)")
def dataset_rows(dataset_id: str, status: str | None = Query(None, pattern="^(accepted|warning|rejected)$"),
                 page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                 session: Session = Depends(get_session), _: str = Depends(require_reader)):
    if session.get(Dataset, dataset_id) is None:
        raise HTTPException(404, "Dataset not found")
    q = select(SourceReference).where(SourceReference.dataset_id == dataset_id)
    if status:
        q = q.where(SourceReference.status == status)
    total = session.scalar(select(func.count()).select_from(q.subquery()))
    rows = session.scalars(q.order_by(SourceReference.row_number).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size,
            "rows": [SourceRowOut.model_validate(r).model_dump() for r in rows]}
