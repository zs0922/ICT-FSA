# Instruction-fetch simulation comparison

ELF preloaded instructions; excludes upload. This is NOT a board speedup measurement.

|Array|Seq|MMIO cycles|Fetch cycles|MMIO bubble|Fetch bubble|Bitwise equal|
|---:|---:|---:|---:|---:|---:|---|
|4|4|369|178|154|11|yes|
|4|8|1095|456|658|42|yes|
|4|16|3669|1313|2530|105|yes|
|16|16|445|323|111|38|yes|
|16|32|1187|945|330|132|yes|
|16|64|3796|3091|1089|428|yes|
|16|1024|776754|568290|220067|11647|yes|
