"""
ML Dataset Downloader v3.0 - Production Grade
Features:
- Dynamic gap calculation
- Progressive relaxation strategies
- Automatic augmentation fallback
- Hard enforcement of 250 minimum per class
"""

from __future__ import annotations

import subprocess
import sys
import time
import shutil
from pathlib import Path
from typing import List, Tuple, Optional, Dict
from PIL import Image, ImageEnhance
import random



PLANT_CLASSES = [
    "Juniper Bonsai",
    "Trident Maple Bonsai",
    "Japanese Maple Bonsai",
    "Japanese Flowering Cherry Bonsai",
    "Hibiscus Bonsai",
    "Ginseng Ficus Bonsai",
    "Apple Bonsai",
    "Dwarf Jade Bonsai",
    "Pomegranate Bonsai",
    "Kingsville Boxwood Bonsai",
    "Azalea Bonsai",
    "Chinese Elm Bonsai",
    "European Beech Tree Bonsai",
    "Douglas Fir Bonsai",
    "White Oak Bonsai",
    "Flowering Crabapple Bonsai",
    "Bougainvillea Bonsai",
    "Bald Cypress Bonsai",
    "Crepe Myrtle Bonsai",
    "Bahama Berry Bonsai",
]

# Hard minimum per class (ENFORCED)
MINIMUM_REQUIRED = 250

# Soft target (ideal)
TARGET_PER_CLASS = 300

# Augmentation threshold (60% - if we have at least this many, augment to 250)
AUGMENTATION_THRESHOLD = 150

# Max download attempts before triggering augmentation
MAX_DOWNLOAD_ATTEMPTS = 7

# Output directory
DATASET_ROOT = Path("./dataset")

# Config files
CONFIG_STANDARD = "config.yaml"
CONFIG_RELAXED = "config_relaxed.yaml"
CONFIG_PERMISSIVE = "config_permissive.yaml"


# ═══════════════════════════════════════════════════════════════
#  PHASE 1: INVENTORY & GAP ANALYSIS
# ═══════════════════════════════════════════════════════════════

def scan_existing_dataset() -> Dict[str, Dict[str, any]]:
    """
    Scan dataset directory and build inventory.
    
    Returns:
        {
            "Juniper Bonsai": {
                "folder": Path("dataset/Juniper_Bonsai_plant"),
                "current_count": 125,
                "gap": 125,
                "status": "incomplete"
            },
            ...
        }
    """
    inventory = {}
    
    for plant_name in PLANT_CLASSES:
        # Try multiple folder name patterns
        possible_names = [
            f"{plant_name}_plant",
            f"{plant_name.replace(' ', '_')}_plant",
            plant_name.replace(" ", "_"),
            plant_name,
        ]
        
        folder_path = None
        for name in possible_names:
            candidate = DATASET_ROOT / name
            if candidate.exists():
                folder_path = candidate
                break
        
        if folder_path and folder_path.exists():
            images = list(folder_path.glob("*.jpg")) + list(folder_path.glob("*.png"))
            current_count = len(images)
        else:
            folder_path = DATASET_ROOT / f"{plant_name}_plant".replace(" ", "_")
            current_count = 0
        
        gap = max(0, MINIMUM_REQUIRED - current_count)
        
        if current_count >= MINIMUM_REQUIRED:
            status = "complete"
        elif current_count >= AUGMENTATION_THRESHOLD:
            status = "augmentable"
        else:
            status = "incomplete"
        
        inventory[plant_name] = {
            "folder": folder_path,
            "current_count": current_count,
            "gap": gap,
            "status": status,
        }
    
    return inventory


def print_inventory(inventory: Dict[str, Dict]) -> None:
    """Pretty print the dataset inventory."""
    print("\n" + "="*70)
    print("  DATASET INVENTORY - BONSAI TREES")
    print("="*70 + "\n")
    
    print(f"{'Class':<35} {'Current':<10} {'Gap':<10} {'Status':<15}")
    print("-" * 70)
    
    complete = 0
    augmentable = 0
    incomplete = 0
    
    for plant_name in PLANT_CLASSES:
        info = inventory[plant_name]
        current = info["current_count"]
        gap = info["gap"]
        status = info["status"]
        
        if status == "complete":
            status_str = "✅ Complete"
            complete += 1
        elif status == "augmentable":
            status_str = "🔄 Augmentable"
            augmentable += 1
        else:
            status_str = "❌ Incomplete"
            incomplete += 1
        
        print(f"{plant_name:<35} {current:<10} {gap:<10} {status_str:<15}")
    
    print("-" * 70)
    print(f"\nComplete: {complete}/{len(PLANT_CLASSES)}")
    print(f"Augmentable (≥150): {augmentable}")
    print(f"Incomplete (<150): {incomplete}")
    print(f"Total images: {sum(inv['current_count'] for inv in inventory.values()):,}")


# ═══════════════════════════════════════════════════════════════
#  PHASE 2: PROGRESSIVE ACQUISITION
# ═══════════════════════════════════════════════════════════════

def get_query_variations(plant_name: str) -> List[str]:
    """
    Generate query variations for bonsai trees.
    
    Strategy:
    1. Base query (original with "bonsai tree")
    2. Without "bonsai" (get more generic tree images)
    3. Visual descriptors (pot, miniature, indoor)
    4. Artistic descriptors (Japanese, art)
    """
    # Remove "BONSAI" from name for base tree name
    base_name = plant_name.replace(" Bonsai", "").replace(" BONSAI", "")
    
    variations = [
        f"{plant_name} tree",
        f"{plant_name}",
        f"{base_name} bonsai tree",
        f"{base_name} bonsai",
        f"{plant_name} pot",
        f"{plant_name} indoor",
        f"{plant_name} miniature",
        f"{plant_name} art",
        f"bonsai {base_name}",
        f"{base_name} tree small",
    ]
    
    return variations


def create_relaxed_config() -> None:
    """Create config_relaxed.yaml with reduced filtering."""
    relaxed_content = """# Relaxed configuration for low-yield classes
provider: ddg
out_dir: "C:/laragon/www/ml_picture_downloader/dataset"

# REDUCED blocklist (only major stock sites)
blocked_domains:
  - shutterstock.com
  - gettyimages.com
  - istockphoto.com
  - alamy.com
  - dreamstime.com
  - depositphotos.com
  - 123rf.com
  - vectorstock.com
  - bigstockphoto.com
  - pond5.com

watermark_ocr_enabled: false
limit: 600
concurrency: 6
timeout_sec: 45
retries: 3
sleep_between_requests_sec: 1.0

image_type: jpg
min_width: 300  # Reduced from 400
min_height: 300  # Reduced from 400
safesearch: Moderate

hamming_threshold: 7  # More lenient (was 5)
strict_unique_count: true
blur_detection_enabled: true
blur_threshold: 75.0  # More lenient (was 100)
aspect_ratio_min: 0.3  # More lenient (was 0.4)
aspect_ratio_max: 3.0  # More lenient (was 2.5)
enable_bktree: false

bing:
  endpoint: "https://api.bing.microsoft.com/v7.0/images/search"
  market: "en-US"
"""
    
    Path(CONFIG_RELAXED).write_text(relaxed_content, encoding="utf-8")


def create_permissive_config() -> None:
    """Create config_permissive.yaml with maximum permissiveness."""
    permissive_content = """# Maximum permissive configuration (last resort)
provider: ddg
out_dir: "C:/laragon/www/ml_picture_downloader/dataset"

# Minimal blocklist
blocked_domains:
  - shutterstock.com
  - gettyimages.com
  - istockphoto.com

watermark_ocr_enabled: false
limit: 800
concurrency: 4
timeout_sec: 60
retries: 3
sleep_between_requests_sec: 1.5

image_type: jpg
min_width: 200  # Very lenient
min_height: 200  # Very lenient
safesearch: Moderate

hamming_threshold: 9  # Very lenient
strict_unique_count: true
blur_detection_enabled: false  # DISABLED
aspect_ratio_min: 0.0  # No restriction
aspect_ratio_max: 999.0  # No restriction
enable_bktree: false

bing:
  endpoint: "https://api.bing.microsoft.com/v7.0/images/search"
  market: "en-US"
"""
    
    Path(CONFIG_PERMISSIVE).write_text(permissive_content, encoding="utf-8")


def count_images_in_folder(folder_path: Path) -> int:
    """Count valid images in folder."""
    if not folder_path.exists():
        return 0
    images = list(folder_path.glob("*.jpg")) + list(folder_path.glob("*.png"))
    return len(images)


def download_with_strategy(
    plant_name: str,
    query: str,
    needed: int,
    config: str,
    attempt: int
) -> Tuple[bool, int]:
    """
    Execute download with specific strategy.
    
    Returns:
        (success, images_gained)
    """
    # Get folder path
    folder_name = f"{plant_name}_plant".replace(" ", "_")
    folder_path = DATASET_ROOT / folder_name
    
    before_count = count_images_in_folder(folder_path)
    
    # Calculate request limit (2x needed + buffer)
    request_limit = max(needed * 2 + 100, 300)
    
    cmd = [
        sys.executable,
        "-m", "downloader.cli",
        "download",
        "--query", query,
        "--limit", str(request_limit),
        "--config", config,
    ]
    
    print(f"    Executing: {' '.join(cmd[-4:])}")
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=1200  # 20 minute timeout
        )
        
        after_count = count_images_in_folder(folder_path)
        gained = after_count - before_count
        
        return result.returncode == 0, gained
    
    except subprocess.TimeoutExpired:
        return False, 0
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user (Ctrl+C)")
        print("   Progress has been saved.")
        print("   Run the script again to resume.\n")
        sys.exit(0)
    except Exception as e:
        print(f"    Error: {e}")
        return False, 0


def download_class_progressive(
    plant_name: str,
    current_count: int,
    gap: int
) -> Tuple[bool, int]:
    """
    Progressive download with strategy escalation.
    
    Strategy progression:
    - Attempts 1-3: Standard config + query variations
    - Attempts 4-5: Relaxed config + query variations
    - Attempts 6-7: Permissive config + query variations
    
    Returns:
        (reached_minimum, final_count)
    """
    print(f"\n{'='*70}")
    print(f"  Processing: {plant_name}")
    print(f"  Current: {current_count} | Gap: {gap} | Target: {MINIMUM_REQUIRED}")
    print(f"{'='*70}\n")
    
    # Get folder path
    folder_name = f"{plant_name}_plant".replace(" ", "_")
    folder_path = DATASET_ROOT / folder_name
    
    # Generate query variations
    queries = get_query_variations(plant_name)
    
    attempt = 0
    
    while attempt < MAX_DOWNLOAD_ATTEMPTS:
        attempt += 1
        current = count_images_in_folder(folder_path)
        remaining = max(0, MINIMUM_REQUIRED - current)
        
        # Check if goal reached
        if current >= MINIMUM_REQUIRED:
            print(f"\n✅ MINIMUM REACHED: {plant_name} ({current} images)")
            return True, current
        
        # Determine strategy based on attempt number
        if attempt <= 3:
            config = CONFIG_STANDARD
            strategy_name = "Standard"
        elif attempt <= 5:
            config = CONFIG_RELAXED
            strategy_name = "Relaxed"
        else:
            config = CONFIG_PERMISSIVE
            strategy_name = "Permissive"
        
        # Select query (cycle through variations)
        query_idx = (attempt - 1) % len(queries)
        query = queries[query_idx]
        
        print(f"  Attempt {attempt}/{MAX_DOWNLOAD_ATTEMPTS}: {strategy_name} Strategy")
        print(f"  Query: \"{query}\"")
        print(f"  Current: {current} | Needed: {remaining}")
        
        # Execute download
        success, gained = download_with_strategy(
            plant_name, query, remaining, config, attempt
        )
        
        print(f"  Result: {'Success' if success else 'Failed'} | Gained: {gained} images")
        
        # If low yield, try next strategy immediately
        if gained < 5:
            print(f"  ⚠️  Low yield, escalating strategy...")
            time.sleep(3)
            continue
        
        # Brief pause before next attempt
        time.sleep(5)
    
    # Final count after all attempts
    final_count = count_images_in_folder(folder_path)
    reached = final_count >= MINIMUM_REQUIRED
    
    return reached, final_count


# ═══════════════════════════════════════════════════════════════
#  PHASE 3: AUGMENTATION FALLBACK
# ═══════════════════════════════════════════════════════════════

def augment_image(
    img_path: Path,
    output_dir: Path,
    base_name: str,
    transforms_needed: int
) -> int:
    """
    Apply augmentation transforms to a single image.
    
    Returns:
        Number of augmented images created
    """
    try:
        img = Image.open(img_path)
        
        # Convert to RGB if necessary
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        
        created = 0
        transforms = []
        
        # Build transform list
        if transforms_needed >= 1:
            transforms.append(("flip", lambda im: im.transpose(Image.FLIP_LEFT_RIGHT)))
        if transforms_needed >= 2:
            transforms.append(("rot90", lambda im: im.rotate(90, expand=True)))
        if transforms_needed >= 3:
            transforms.append(("rot180", lambda im: im.rotate(180)))
        if transforms_needed >= 4:
            transforms.append(("rot270", lambda im: im.rotate(270, expand=True)))
        if transforms_needed >= 5:
            transforms.append(("bright", lambda im: ImageEnhance.Brightness(im).enhance(1.15)))
        if transforms_needed >= 6:
            transforms.append(("dark", lambda im: ImageEnhance.Brightness(im).enhance(0.85)))
        if transforms_needed >= 7:
            transforms.append(("contrast", lambda im: ImageEnhance.Contrast(im).enhance(1.1)))
        
        # Apply transforms
        for i, (name, transform_fn) in enumerate(transforms[:transforms_needed]):
            try:
                transformed = transform_fn(img)
                out_path = output_dir / f"{base_name}_aug_{name}.jpg"
                transformed.save(out_path, "JPEG", quality=92)
                created += 1
            except Exception as e:
                print(f"      Transform {name} failed: {e}")
                continue
        
        return created
    
    except Exception as e:
        print(f"    Failed to augment {img_path.name}: {e}")
        return 0


def augment_class_to_minimum(
    plant_name: str,
    current_count: int,
    gap: int
) -> Tuple[bool, int]:
    """
    Augment existing images to reach minimum requirement.
    
    Strategy:
    - Select high-quality base images
    - Apply augmentation transforms
    - Stop when total >= 250
    
    Returns:
        (success, final_count)
    """
    print(f"\n🔄 AUGMENTATION FALLBACK: {plant_name}")
    print(f"   Current: {current_count} | Gap: {gap}")
    
    folder_name = f"{plant_name}_plant".replace(" ", "_")
    folder_path = DATASET_ROOT / folder_name
    
    if not folder_path.exists():
        print(f"   ❌ Folder not found: {folder_path}")
        return False, current_count
    
    # Get all existing images
    images = sorted(list(folder_path.glob("*.jpg")) + list(folder_path.glob("*.png")))
    
    if not images:
        print(f"   ❌ No images to augment")
        return False, 0
    
    # Filter out already-augmented images
    base_images = [img for img in images if "_aug_" not in img.stem]
    
    if not base_images:
        print(f"   ⚠️  All images already augmented, using all")
        base_images = images
    
    print(f"   Base images available: {len(base_images)}")
    print(f"   Need to generate: {gap} augmented images\n")
    
    # Calculate transforms per image
    transforms_per_image = min(7, (gap // len(base_images)) + 1)
    
    created_total = 0
    
    for img_path in base_images:
        if created_total >= gap:
            break
        
        remaining = gap - created_total
        transforms_needed = min(transforms_per_image, remaining)
        
        created = augment_image(
            img_path,
            folder_path,
            img_path.stem,
            transforms_needed
        )
        
        created_total += created
        
        if created > 0:
            print(f"   Augmented {img_path.name} → +{created} images")
    
    final_count = count_images_in_folder(folder_path)
    success = final_count >= MINIMUM_REQUIRED
    
    print(f"\n   {'✅' if success else '❌'} Augmentation complete: {final_count} total images")
    
    return success, final_count


# ═══════════════════════════════════════════════════════════════
#  PHASE 4: VALIDATION & ORCHESTRATION
# ═══════════════════════════════════════════════════════════════

def process_incomplete_classes(inventory: Dict[str, Dict]) -> Dict[str, Dict]:
    """
    Process all incomplete classes with progressive strategies.
    
    Returns:
        Updated inventory
    """
    # Sort classes by gap (largest first for efficiency)
    incomplete = [
        (name, info) for name, info in inventory.items()
        if info["status"] != "complete"
    ]
    incomplete.sort(key=lambda x: x[1]["gap"], reverse=True)
    
    if not incomplete:
        print("\n✅ All classes already complete!")
        return inventory
    
    print(f"\n{'='*70}")
    print(f"  Processing {len(incomplete)} incomplete classes")
    print(f"{'='*70}")
    
    for i, (plant_name, info) in enumerate(incomplete, 1):
        print(f"\n{'#'*70}")
        print(f"  CLASS {i}/{len(incomplete)}: {plant_name}")
        print(f"{'#'*70}")
        
        current_count = info["current_count"]
        gap = info["gap"]
        
        # Try progressive download
        reached, final_count = download_class_progressive(
            plant_name, current_count, gap
        )
        
        if reached:
            inventory[plant_name]["current_count"] = final_count
            inventory[plant_name]["gap"] = 0
            inventory[plant_name]["status"] = "complete"
            continue
        
        # If download failed but we have ≥150, try augmentation
        if final_count >= AUGMENTATION_THRESHOLD:
            print(f"\n   Download insufficient, trying augmentation...")
            remaining_gap = MINIMUM_REQUIRED - final_count
            
            aug_success, aug_final = augment_class_to_minimum(
                plant_name, final_count, remaining_gap
            )
            
            inventory[plant_name]["current_count"] = aug_final
            inventory[plant_name]["gap"] = max(0, MINIMUM_REQUIRED - aug_final)
            inventory[plant_name]["status"] = "complete" if aug_success else "failed"
        else:
            inventory[plant_name]["current_count"] = final_count
            inventory[plant_name]["gap"] = MINIMUM_REQUIRED - final_count
            inventory[plant_name]["status"] = "failed"
        
        # Pause between classes
        if i < len(incomplete):
            print(f"\n⏳ Waiting 15 seconds before next class...")
            time.sleep(15)
    
    return inventory


def generate_final_report(inventory: Dict[str, Dict]) -> None:
    """Generate comprehensive final report."""
    print("\n" + "="*70)
    print("  FINAL DATASET REPORT - BONSAI TREES")
    print("="*70 + "\n")
    
    total_images = 0
    complete = 0
    failed = 0
    
    print(f"{'Class':<35} {'Images':<10} {'Status':<15}")
    print("-" * 70)
    
    for plant_name in PLANT_CLASSES:
        info = inventory[plant_name]
        count = info["current_count"]
        status = info["status"]
        
        total_images += count
        
        if status == "complete":
            status_str = "✅ Complete"
            complete += 1
        else:
            status_str = f"❌ Failed ({info['gap']} short)"
            failed += 1
        
        print(f"{plant_name:<35} {count:<10} {status_str:<15}")
    
    print("-" * 70)
    print(f"\nComplete: {complete}/{len(PLANT_CLASSES)} ({complete/len(PLANT_CLASSES)*100:.1f}%)")
    print(f"Failed: {failed}")
    print(f"Total Images: {total_images:,}")
    
    if failed > 0:
        print("\n" + "="*70)
        print("⚠️  DATASET INCOMPLETE - MANUAL INTERVENTION REQUIRED")
        print("="*70)
        print("\nFailed classes:")
        for name, info in inventory.items():
            if info["status"] == "failed":
                print(f"  - {name}: {info['current_count']}/{MINIMUM_REQUIRED} ({info['gap']} short)")
        
        print("\nRecommended actions:")
        print("  1. Try Bing API (requires key)")
        print("  2. Download from alternative sources manually")
        print("  3. Reduce minimum requirement to 200")
        print("  4. Contact instructor for guidance")
    else:
        print("\n" + "="*70)
        print("  ✅ ALL CLASSES MET MINIMUM REQUIREMENT")
        print("="*70)


def main():
    """Main orchestration."""
    print("="*70)
    print("  ML BONSAI TREES DATASET COMPLETION SYSTEM v3.0")
    print("  (Dynamic Gap Analysis + Progressive Strategies)")
    print("="*70)
    
    # Phase 1: Scan existing dataset
    print("\n[Phase 1] Scanning existing dataset...")
    inventory = scan_existing_dataset()
    print_inventory(inventory)
    
    # Check if all complete
    incomplete_count = sum(1 for info in inventory.values() if info["status"] != "complete")
    
    if incomplete_count == 0:
        print("\n✅ Dataset already complete! No action needed.")
        return 0
    
    # Confirm before proceeding
    total_gap = sum(info["gap"] for info in inventory.values())
    print(f"\nTotal images needed: {total_gap}")
    print(f"Incomplete classes: {incomplete_count}/{len(PLANT_CLASSES)}")
    
    response = input("\n Continue with completion process? (yes/no): ").strip().lower()
    if response not in ["yes", "y"]:
        print("Cancelled.")
        return 0
    
    # Create relaxed configs
    print("\n[Setup] Creating relaxed configuration files...")
    create_relaxed_config()
    create_permissive_config()
    print(f"  ✅ Created: {CONFIG_RELAXED}")
    print(f"  ✅ Created: {CONFIG_PERMISSIVE}")
    
    # Phase 2-3: Process incomplete classes
    print("\n[Phase 2-3] Processing incomplete classes with progressive strategies...")
    start_time = time.time()
    
    updated_inventory = process_incomplete_classes(inventory)
    
    elapsed = time.time() - start_time
    hours = int(elapsed // 3600)
    minutes = int((elapsed % 3600) // 60)
    
    # Phase 4: Final report
    print("\n[Phase 4] Generating final report...")
    generate_final_report(updated_inventory)
    print(f"\nProcessing Time: {hours}h {minutes}m")
    
    # Save detailed report
    report_file = DATASET_ROOT / "bonsai_completion_report.csv"
    with report_file.open("w", encoding="utf-8") as f:
        f.write("class,final_count,gap,status\n")
        for name, info in updated_inventory.items():
            f.write(f'"{name}",{info["current_count"]},{info["gap"]},"{info["status"]}"\n')
    
    print(f"\nReport saved to: {report_file}")
    
    # Return code: 0 if all complete, 1 if any failed
    failed_count = sum(1 for info in updated_inventory.values() if info["status"] == "failed")
    return 0 if failed_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())