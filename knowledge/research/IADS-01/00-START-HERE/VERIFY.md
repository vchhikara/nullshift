# Integrity and reproducibility verification

Extract the ZIP into a new directory. Run from the extracted `IADS-01` directory with Python 3.9+:

```sh
python 00-START-HERE/verify.py
```

This checks manifest payload sizes/hashes, SHA256 entries, unique source IDs/URLs, upstream Git blob identity for acquired originals, required files, all 16 numbered sections, and relative Markdown links. It does not assert external URLs remain available, nor authenticate the author of a hash manifest; integrity is not signature-based authenticity. The manifest lists every payload file excluding itself and `SHA256SUMS.txt` to avoid a recursive hash; `SHA256SUMS.txt` covers payload plus manifest, not itself. On POSIX with GNU coreutils, `sha256sum -c SHA256SUMS.txt` also works. Run verification before regeneration, because re-running experiments can change archived files or versions.

See the [simulation validation](../08-Synthetic-Data-Generation/VALIDATION.json) and [executed baseline results](../12-Benchmarking/SYNTHETIC-RESULTS.md). Original fixture validation included byte-identical deterministic regeneration. No production IGA integration was tested. Source URLs were checked during research to varying depth; the registry records evidence level and acquisition limitations. External URLs are not rechecked by the offline verifier.
