# Generated Diff

Compare two generated output directories without treating CRLF/LF drift as a code change. The report separates line-ending-only differences, substantive changes, newly missing files, and extra files.

```sh
python generated_diff.py baseline generated --suffix .ts
```

Run the generator twice using identical inputs and compare the actual outputs, not just `git diff`. By default any difference returns 1. Use `--ignore-eol-only` if only CRLF differences are acceptable; unexpected files and changed text still return 1. Exit 2 means there was no matching input or something could not be read.

UTF-8 only, at most 8 MiB per compared file, no symlinks. It does not change files, infer semantic equivalence, ignore a BOM or missing final newline, or compare files outside the requested suffixes. Compared relative paths are reported, not contents.

## Kiota example

The included OpenAPI fixture generated three TypeScript files with CRLF using the verified Kiota 1.40.0 Windows release. Comparing those files to copies normalized to LF reported exactly three EOL-only differences. The optional cross-platform workflow has not established Linux parity: its Linux runner stopped before generating because its archive did not match the declared release checksum.

## Diagnose one integer field in text records

When a generator appears to change just one field, compare two output
directories without declaring those changes harmless:

```sh
python generated_diff.py expected freshly-recorded --suffix .txt --integer-field uid --record-prefix "  ev "
```

The optional `field_only` array lists files whose differing lines all start
with that literal prefix and differ only in the value of exactly one
whitespace-delimited integer field on each line. Changed ordering, spacing,
line endings mixed with value edits, unknown values, duplicated field tokens
and additional edits are not classified as field-only. This is a textual
diagnostic, not a semantic equivalence check. Field-only changes still exit
1, even with `--ignore-eol-only`. Without these options the report is unchanged.
