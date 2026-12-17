---
title: Checking a Linux service
slug: checking-a-linux-service
author: Example Author
date: '2026-01-06'
published: true
category: Systems Infrastructure
description: Start with a status check when a service stops responding.
---

Check the service state before changing its configuration.

## Inspect the current state

On a system that uses systemd, run `systemctl status SERVICE` with the real unit name.
Read the status and recent messages together. Note when the error began so you can compare
the timestamp with a deployment or configuration change.
