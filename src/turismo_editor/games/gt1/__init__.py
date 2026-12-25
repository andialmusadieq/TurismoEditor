"""Gran Turismo 1 (PS1) save package: checksum, models, diagnostics, diff, and handler."""

from .checksum import (
    GT1_EDC_RELATIVE_TO_DATA,
    GT1_EDC_RELATIVE_TO_SC,
    GT1_SAVE_DATA_SIZE,
    compute_gt1_edc,
)
from .diff import diff_gt1_save_data
from .doctor import auto_fix_gt1_save, diagnose_gt1_save
from .handler import GT1GameHandler
from .models import (
    GT1_GARAGE_CAR_SIZE,
    GT1_LICENSE_CLASSES,
    GT1_MAX_CREDITS,
    GT1_MAX_GARAGE_CARS,
    GT1_PART_FIELDS,
    GT1_TESTS_PER_LICENSE,
    GT1Damper,
    GT1GarageCar,
    GT1LicenseResult,
    GT1SaveData,
)

__all__ = [
    "GT1Damper",
    "GT1GameHandler",
    "GT1GarageCar",
    "GT1LicenseResult",
    "GT1SaveData",
    "GT1_EDC_RELATIVE_TO_DATA",
    "GT1_EDC_RELATIVE_TO_SC",
    "GT1_GARAGE_CAR_SIZE",
    "GT1_LICENSE_CLASSES",
    "GT1_MAX_CREDITS",
    "GT1_MAX_GARAGE_CARS",
    "GT1_PART_FIELDS",
    "GT1_SAVE_DATA_SIZE",
    "GT1_TESTS_PER_LICENSE",
    "auto_fix_gt1_save",
    "compute_gt1_edc",
    "diagnose_gt1_save",
    "diff_gt1_save_data",
]
