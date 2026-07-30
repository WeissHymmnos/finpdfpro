# Config YAML files

Canonical copies ship **inside the package**:

```
src/finreportparser/configs/
  default.yaml      # balanced mode
  fast.yaml         # lite / speed-first
  max_quality.yaml  # max-quality / quality profile
```

Files in this directory are **mirrors** for local browsing and scripting.
`finreportparser.config.find_configs_dir()` prefers the package-local path.

When editing mode defaults, update **both** trees or only the package path
(package wins at runtime).
