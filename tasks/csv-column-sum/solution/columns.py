import csv
import io


def sum_column(csv_text: str, column: str) -> float:
    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None or column not in reader.fieldnames:
        raise KeyError(column)
    total = 0.0
    for row in reader:
        total += float(row[column])
    return total
