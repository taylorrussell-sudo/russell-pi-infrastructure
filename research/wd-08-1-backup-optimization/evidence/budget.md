# Fictional headroom · MiB and first day at threshold

|Case|30|60|90|Apr 30|365|Warning|Floor|Zero|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|A development|248.0|-1552.0|-3352.0|-5212.0|-19852.0|9|18|35|
|B daily|1088.0|128.0|-832.0|-1824.0|-9632.0|16|32|64|
|C plus weekly|976.0|-96.0|-1168.0|-2300.0|-11088.0|15|29|57|
|D identical copy|1088.0|128.0|-832.0|-1824.0|-9632.0|17|33|65|
|D2 dual sensitivity|1095.0|141.9|-811.1|-1795.9|-9547.3|17|33|65|
|E review only|1088.0|128.0|-832.0|-1824.0|-9632.0|12|28|60|
|E sensitivity|1408.0|1088.0|768.0|416.0|-1632.0|12|28|140|
|F low base + v1|1883.9|1676.2|1468.4|1212.9|-962.9|81|143|258|
|F low base + high v1|1802.8|1330.8|858.8|218.0|-5572.3|47|80|131|
|G low base + monthly|1800.0|1633.0|1460.0|1286.0|-95.0|77|168|349|
|H low base + stress|1339.0|864.0|351.0|-140.0|-4166.0|19|50|112|
|I v1 + drift/retry|1775.9|1460.2|1144.4|778.9|-2268.9|57|102|184|
|I monthly + drift/retry|1692.0|1417.0|1136.0|852.0|-1401.0|51|105|214|
|J flat low all-in|1988.0|1928.0|1868.0|1806.0|1318.0|256|>365|>365|

## Day 121 components

|Case|Repository growth estimate|Other|Additional archive provision|Extra peak exposure|Lowest free through day 121|
|---|---:|---:|---:|---:|---:|
|A development|7260.0|0.0|0.0|0.0|-5212.0|
|B daily|3872.0|0.0|0.0|0.0|-1824.0|
|C plus weekly|4348.0|0.0|0.0|0.0|-2300.0|
|D identical copy|3872.0|0.0|0.0|0.0|-1824.0|
|D2 dual sensitivity|3843.9|0.0|0.0|0.0|-1795.9|
|E review only|3872.0|0.0|0.0|128.0|-1952.0|
|E sensitivity|1632.0|0.0|0.0|128.0|256.0|
|F low base + v1|835.1|0.0|0.0|0.0|1212.9|
|F low base + high v1|1830.0|0.0|0.0|0.0|218.0|
|G low base + monthly|660.0|0.0|102.0|0.0|1286.0|
|H low base + stress|1701.2|0.0|486.8|0.0|-140.0|
|I v1 + drift/retry|1027.1|242.0|0.0|0.0|778.9|
|I monthly + drift/retry|852.0|242.0|102.0|0.0|852.0|
|J flat low all-in|242.0|0.0|0.0|0.0|1806.0|

## Remaining daily allowance after floor · MiB/day before gate work and unrelated usage

|Days|Included|Separate v1|High v1|Monthly|Stress|
|---:|---:|---:|---:|---:|---:|
|30|34.13|32.66|29.96|30.40|15.03|
|60|17.07|14.87|9.11|14.42|1.60|
|90|11.38|8.94|2.16|9.02|-3.30|
|121|8.46|5.56|-2.66|6.30|-5.49|
|365|2.81|-1.44|-14.07|0.98|-10.18|

## Illustrative resource checks

|Available|Rate each way|Local MiB|RAM margin|Callout s|Whole job s|Separate restore s|Timing screen|
|---:|---:|---:|---:|---:|---:|---:|---:|
|512|1|11264|-444|215.0|355.0|178.75|True|
|1280|1|11264|324|215.0|355.0|178.75|True|
|1280|0.5|11264|324|370.0|510.0|297.5|False|
