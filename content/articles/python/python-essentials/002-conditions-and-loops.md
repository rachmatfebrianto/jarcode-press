---
title: Conditions and loops
slug: conditions-and-loops
author: Example Author
date: '2026-01-05'
published: true
category: Python
description: Use a condition to choose which values a loop processes.
series: Python Essentials
lesson: 2
---

A loop visits each value in an iterable. Use an `if` statement to skip work when the value
fails a check.

## Count matching values

```python
count = 0
for number in [3, 8, 11, 14]:
    if number % 2 == 0:
        count += 1
print(count)
```

The loop counts two even numbers.
