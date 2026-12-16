# 从 CSV 或 JSON 文件导入曲线，并自动注册方法
import csv
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models import Curve, ImputationMethod
from src.schemas import CurveImport


def import_curves(db: Session, path: Path) -> tuple[int, int]:
    # 读取 JSON 文件，转换成曲线对象，再一起保存。
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("Expected a JSON list of curves")

    curves = []
    for record in records:
        curve = CurveImport.model_validate(record)
        curves.append(curve)

    with db.begin():
        return import_curve_records(db, curves)


def import_csv(db: Session, path: Path) -> tuple[int, int]:
    # 导入分号分隔的原始曲线 CSV：表头为频率，每行一条曲线。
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
    # 相同数据跳过；不覆盖已经存在的曲线。
    inserted = 0
    skipped = 0
    for curve in curves:
        if db.get(ImputationMethod, curve.method) is None:
            db.add(ImputationMethod(key=curve.method, display_name=curve.method, description=""))
        # 数据库的 JSON 字段保存普通字典，每个字典代表一个测量点。
        points = []
        for point in curve.points:
            points.append(point.model_dump())

        existing = db.scalar(select(Curve).where(Curve.external_id == curve.external_id))
        if existing:
            if (
                existing.sample_key != curve.sample_key
                or existing.method != curve.method
                or existing.points != points
                or existing.metrics != curve.metrics
            ):
                raise ValueError(f"Existing curve {curve.external_id!r} differs; import aborted")
            skipped += 1
            continue

        new_curve = Curve(
            external_id=curve.external_id,
            sample_key=curve.sample_key,
            method=curve.method,
            points=points,
            metrics=curve.metrics,
        )
        db.add(new_curve)
        inserted += 1
    return inserted, skipped
