# Instruction-fetch simulation comparison

ELF preloaded instructions; excludes upload. This is NOT a board speedup measurement.

|Array|Seq|MMIO cycles|Fetch cycles|MMIO bubble|Fetch bubble|Bitwise equal|
|---:|---:|---:|---:|---:|---:|---|
|4|4|368|177|153|10|yes|
|4|8|1083|429|646|15|yes|
|4|16|3635|1234|2496|26|yes|
|16|16|444|321|110|37|yes|
|16|32|1175|866|318|53|yes|
|16|64|3762|2751|1055|88|yes|
