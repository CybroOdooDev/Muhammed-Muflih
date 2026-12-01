# Real Estate - Property Foundation (`rem_base`)

**Module 1 of the GCC Real Estate Suite for Odoo 20 (LGPL-3)**

Author: **Cybrosys Techno Solutions** (<https://www.cybrosys.com>)  
Version: `20.0.1.0.0`  
Category: `Real Estate`  
License: `LGPL-3`  

---

## Overview

`rem_base` provides the foundational property master data structure and operations backbone for the GCC Real Estate Suite:

1. **4-Level Hierarchy**: Community (Master Project) &rarr; Building &rarr; Floor &rarr; Unit.
2. **Comprehensive Unit Types**: Residential (Studio, 1BR-4BR, Villa, Townhouse), Commercial Office, Retail Shops, Warehouses, Plots, and Storage.
3. **Dual Area Tracking**: Internal area, balcony area, total area (sq ft / m²).
4. **Extensible Status Engine**: Priority-driven unit state (`available`, `reserved`, `booked`, `leased`, `occupied`, `sold`, `blocked`, `maintenance`) with manual blocking and extension hooks for leasing/sales modules.
5. **Unit Split & Merge**: Split large spaces into multiple units (with area conservation validation) or merge multiple units into a combined unit, preserving lineage and contract safety.
6. **Unit Ownership Register**: Full joint-ownership support with active share calculation (&le; 100%) and strict 100% share constraint for sold units.
7. **Parking Bay Management**: Covered, Open, and EV bays allocated to units or rentable separately.
8. **GCC Partner Compliance**: Arabic name (`name_ar`), National ID / Iqama / Passport / CR numbers and expiries, nationality, and property ownership tracking.
9. **Analytic Accounting**: Automated generation of property-level analytic accounts under the "Property" plan.
10. **Modern Odoo 20 Views & Security**: Built using `<list>` views, expression-based conditions, `res.groups.privilege`, and multi-company record rules.

---

## Functional Test Script

### Test Case 1: Property Hierarchy Navigation
- **Step 1**: Navigate to **Real Estate &rarr; Properties &rarr; Communities**.
- **Step 2**: Open "Dubai Marina Gateway".
- **Expected Result**: See community details, smart buttons showing 2 Buildings and 30 Units, and location coordinates.
- **Step 3**: Click the **Buildings** stat button and open "Marina Gateway Tower A".
- **Expected Result**: Building form shows notebook tabs with 3 Floors, 15 Units, 10 Parking Bays, and assigned amenities.

### Test Case 2: Unit Manual Blocking & Unblocking
- **Step 1**: Navigate to **Real Estate &rarr; Properties &rarr; Units**.
- **Step 2**: Open unit "105" (currently in `available` status).
- **Step 3**: Click the **Block Unit** button in the header. Enter reason: "AC maintenance".
- **Expected Result**: Unit state transitions to `blocked`, a red "Blocked" ribbon appears, and a chatter note is logged.
- **Step 4**: Click the **Unblock Unit** button.
- **Expected Result**: Unit state returns to `available` and ribbon disappears.

### Test Case 3: Unit Splitting with Area Validation
- **Step 1**: Open a large available unit (e.g. 200 sqm).
- **Step 2**: Click **Split Unit** in the header.
- **Step 3**: In the wizard, configure 2 child units:
  - Unit A: 100 sqm
  - Unit B: 100 sqm
- **Step 4**: Click **Confirm Split**.
- **Expected Result**: Parent unit is archived, two new child units are created linked to the parent, with total area conserved.

### Test Case 4: Unit Merging
- **Step 1**: From the Units list, select two adjacent available units in the same building.
- **Step 2**: Open the Merge Units wizard.
- **Step 3**: Specify the new unit number (e.g. "101-102 Combined") and confirm.
- **Expected Result**: Source units are archived, and a new merged unit is created with summed internal and balcony areas and `merged_from_ids` linked.

### Test Case 5: Ownership Register & Constraints
- **Step 1**: Open an available unit and switch its ownership type to `sold`.
- **Step 2**: In the **Ownership** tab, add an owner with 80% share. Save the record.
- **Expected Result**: System raises a validation error stating that a sold unit must have active ownership shares totaling exactly 100%.
- **Step 3**: Adjust share to 100% or add a second joint owner with 20%.
- **Expected Result**: Record saves cleanly, and the owners reflect in the partner's "Owned Units" count.
