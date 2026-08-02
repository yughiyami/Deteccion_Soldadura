"""Retraining configuration for the two YOLO models (Slice 5).

Import-cheap on purpose: nothing here pulls in ``ultralytics``, ``torch``,
``kagglehub`` or ``roboflow``, so ``--dry-run`` and the unit tests work on a
bare host that could never actually train anything.
"""
