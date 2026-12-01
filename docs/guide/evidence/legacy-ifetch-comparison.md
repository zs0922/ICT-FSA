# Same-bit MMIO vs instruction fetch board results

150 MHz; identical safe store-fence scheduling and seed sets. All outputs bitwise equal to PyEasyFloat; no fallback.
Warm values are medians of trials 1 onward (plan-cache hits); trial 0 is retained separately in CSV. These are backend calls, not full-model inference.

|seq|MMIO hardware ms|Fetch hardware ms|HW speedup|MMIO backend ms|Fetch backend ms|Backend speedup|MMIO bubble %|Fetch bubble %|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|16|0.0219|0.0031|7.0075|0.9153|0.6338|1.4442|12.6876|20.4928|
|64|0.0821|0.0230|3.5615|0.9731|0.9464|1.0282|47.3144|20.1943|
|128|0.2354|0.0747|3.1511|1.1083|1.0332|1.0727|62.9716|13.4904|
|256|0.8160|0.2647|3.0822|1.6783|1.1410|1.4708|69.7311|8.4121|
|512|3.5166|0.9878|3.5599|5.0030|2.2317|2.2418|73.6645|4.6932|
|1024|13.2743|3.8948|3.4082|17.8514|8.9673|1.9907|73.3184|4.7037|

Hardware timing excludes host upload. Backend timing includes plan lookup/binding, validation, tensor and instruction transfer, completion, and output readback; reference computation is outside timing.
Bubble/active/diagnostic counters can overlap and must not be summed as mutually exclusive cycle categories.
Only a few sequential samples were taken; not a randomized or steady-state statistical benchmark. File hashes and operator confirmation are not an on-chip build ID.
