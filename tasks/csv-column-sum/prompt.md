Implement `sum_column` in `columns.py`.

`csv_text` is a CSV document with a header row. Return the sum of the named
column as a float. Values may be integers or decimals. Raise `KeyError` when
the column is not in the header. Honor normal CSV quoting.

```python
def sum_column(csv_text: str, column: str) -> float:
    ...
```
