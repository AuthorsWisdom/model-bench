Implement `slugify` in `slug.py`.

Return a lowercase ASCII slug: letters and digits stay, every other run of
characters becomes a single hyphen, and hyphens are stripped from both ends.

```python
def slugify(text: str) -> str:
    ...
```

`slugify("Hello, World!")` is `"hello-world"`.
