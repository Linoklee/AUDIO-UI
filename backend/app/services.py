#读取 CSV、导入曲线和方法包
import csv
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Curve, ImputationMethod
from app.schemas import CurveImport, MethodPackage


def import_curves(db: Session, path: Path) -> tuple[int, int]:
    """读取 JSON 文件，转换成曲线对象，再一起保存。"""
    records = json.loads(path.read_text(encoding="utf-8"))
    curves = [CurveImport.model_validate(record) for record in records]
    with db.begin():
        return import_curve_records(db, curves)


def import_csv(db: Session, path: Path) -> tuple[int, int]:
    """导入分号分隔的原始曲线 CSV：表头为频率，每行一条曲线。"""
    curves = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter=";")
        for row_number, row in enumerate(reader, start=1):
            points = []
            for column, text in row.items():
                frequency = float(column.strip().removesuffix("Hz"))
                text = text.strip()
                value = float(text) if text else None
                points.append(
                    {
                        "frequency_hz": frequency,
                        "value_db": value,
                        "origin": "missing" if value is None else "measured",
                    }
                )

            # 当前只有一个 dataset，没有样本编号列，因此按数据行号生成编号。
            sample_key = f"csv-row-{row_number:06d}"
            curves.append(
                CurveImport(
                    external_id=f"{sample_key}-original",
                    sample_key=sample_key,
                    method="original",
                    points=points,
                )
            )

    with db.begin():
        return import_curve_records(db, curves)


def import_curve_records(db: Session, curves: list[CurveImport]) -> tuple[int, int]:
    """相同数据跳过；不覆盖已经存在的曲线。"""
    inserted = skipped = 0
    for curve in curves:
        if db.get(ImputationMethod, curve.method) is None:
            db.add(ImputationMethod(key=curve.method, display_name=curve.method, description=""))
            db.flush()
        existing = db.scalar(select(Curve).where(Curve.external_id == curve.external_id))
        if existing:
            points = [point.model_dump() for point in curve.points]
            if (
                existing.sample_key != curve.sample_key
                or existing.method != curve.method
                or existing.points != points
                or existing.metrics != curve.metrics
            ):
                raise ValueError(f"Existing curve {curve.external_id!r} differs; import aborted")
            skipped += 1
        else:
            db.add(
                Curve(
                    external_id=curve.external_id,
                    sample_key=curve.sample_key,
                    method=curve.method,
                    points=[point.model_dump() for point in curve.points],
                    metrics=curve.metrics,
                )
            )
            inserted += 1
    db.flush()
    return inserted, skipped


def import_method_package(db: Session, package: MethodPackage) -> tuple[int, int]:
    for curve in package.curves:
        if curve.method != package.method.key:
            raise ValueError("Curve method must match the package method key")
    inserted, skipped = import_curve_records(db, package.curves)
    method = db.get(ImputationMethod, package.method.key)
    method.display_name = package.method.display_name
    method.description = package.method.description
    db.flush()
    return inserted, skipped
