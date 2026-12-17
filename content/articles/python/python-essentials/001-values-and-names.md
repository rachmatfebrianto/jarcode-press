---
title: Values and names
slug: values-and-names
author: Example Author
date: '2026-01-04'
published: true
category: Python
description: See what changes when a Python name is rebound.
series: Python Essentials
lesson: 1
---

A Python assignment binds a name to a value. Run this short example and compare the two names
after the last assignment.

## Try reassigning a name

```python
original = 3
current = original
current = 5
print(original, current)
```

The output is `3 5`. Assigning a new integer to `current` leaves `original` bound to `3`.
