import json
import os
import re
from datetime import datetime
from typing import Any

DATA_FILE = "campus_lost_found.json"

CATEGORIES = {
    1: "Electronics",
    2: "Books",
    3: "Accessories",
    4: "Personal Belongings",
    5: "Others",
}

# Matches PES SRN format such as PES2UG26CS001 (and allows case-insensitive input)
SRN_PATTERN = re.compile(r"^PES\d+UG\d{2}[A-Z]{2,4}\d{3}$", re.IGNORECASE)
DATE_PATTERN = re.compile(r"^\d{2}-\d{2}-\d{4}$")

STOP_WORDS = {
    "a", "an", "the", "with", "and", "or", "for", "of", "in", "on", "to",
    "item", "college", "logo", "campus", "black", "blue", "red", "white",
}


def load_records() -> dict[str, list[dict[str, Any]]]:
    """Load lost and found records from JSON file."""
    default_data = {"lost": [], "found": []}
    if not os.path.exists(DATA_FILE):
        return default_data
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return default_data
        lost = data.get("lost", [])
        found = data.get("found", [])
        return {
            "lost": lost if isinstance(lost, list) else [],
            "found": found if isinstance(found, list) else [],
        }
    except (json.JSONDecodeError, OSError) as exc:
        print(f"Warning: Could not load '{DATA_FILE}' ({exc}). Starting fresh.")
        return default_data


def save_records(data: dict[str, list[dict[str, Any]]]) -> None:
    """Persist lost and found records to JSON file."""
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError as exc:
        print(f"Error: Failed to save records to '{DATA_FILE}': {exc}")


def generate_item_id(records: list[dict[str, Any]], prefix: str) -> str:
    """Generate sequential ID like L101 or F101."""
    nums = []
    for item in records:
        item_id = str(item.get("id", ""))
        match = re.fullmatch(rf"{prefix}(\d+)", item_id, re.IGNORECASE)
        if match:
            nums.append(int(match.group(1)))
    next_num = max(nums, default=100) + 1
    return f"{prefix}{next_num}"


def prompt_non_empty(label: str) -> str:
    while True:
        value = input(f"{label}: ").strip()
        if value:
            return value
        print("Input cannot be empty. Please try again.")


def prompt_srn() -> str:
    while True:
        srn = input("Enter SRN (e.g., PES2UG26CS001): ").strip().upper()
        if SRN_PATTERN.fullmatch(srn):
            return srn
        print("Invalid SRN format. Expected format like PES2UG26CS001.")


def prompt_category() -> str:
    print("Select Category:")
    for k, v in CATEGORIES.items():
        print(f"  {k}. {v}")
    while True:
        choice = input("Enter Category: ").strip()
        if choice.isdigit() and int(choice) in CATEGORIES:
            return CATEGORIES[int(choice)]
        print("Invalid category. Enter a number from 1 to 5.")


def prompt_date(label: str) -> str:
    while True:
        date_str = input(f"{label} (DD-MM-YYYY): ").strip()
        if not DATE_PATTERN.fullmatch(date_str):
            print("Invalid date format. Use DD-MM-YYYY (e.g., 03-12-2026).")
            continue
        try:
            datetime.strptime(date_str, "%d-%m-%Y")
            return date_str
        except ValueError:
            print("Invalid calendar date. Please enter a valid date.")


def tokenize_text(text: str) -> set[str]:
    tokens = {
        tok for tok in re.findall(r"[a-z0-9]+", text.lower())
        if len(tok) > 1 and tok not in STOP_WORDS
    }
    return tokens


def compute_match_score(lost_item: dict[str, Any], found_item: dict[str, Any]) -> tuple[int, list[str]]:
    """Compute a simple rule-based matching score and reasons."""
    score = 0
    reasons = []

    if lost_item["category"].lower() == found_item["category"].lower():
        score += 35
        reasons.append("same category")

    if lost_item["location"].strip().lower() == found_item["location"].strip().lower():
        score += 25
        reasons.append("same location")

    lost_tokens = tokenize_text(f"{lost_item['name']} {lost_item['description']}")
    found_tokens = tokenize_text(f"{found_item['name']} {found_item['description']}")
    overlap = sorted(lost_tokens & found_tokens)
    if overlap:
        score += min(40, len(overlap) * 15)
        reasons.append(f"keywords: {', '.join(overlap)}")

    try:
        d_lost = datetime.strptime(lost_item["date"], "%d-%m-%Y")
        d_found = datetime.strptime(found_item["date"], "%d-%m-%Y")
        day_diff = abs((d_found - d_lost).days)
        if day_diff == 0:
            score += 10
            reasons.append("same date")
        elif day_diff <= 3:
            score += 5
            reasons.append(f"within {day_diff} days")
    except ValueError:
        pass

    return min(score, 100), reasons


class CampusItem:
    def __init__(
        self,
        item_id: str,
        student_name: str,
        srn: str,
        name: str,
        category: str,
        location: str,
        date: str,
        description: str,
        status: str,
    ) -> None:
        self.item_id = item_id
        self.student_name = student_name
        self.srn = srn
        self.name = name
        self.category = category
        self.location = location
        self.date = date
        self.description = description
        self.status = status

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.item_id,
            "student_name": self.student_name,
            "srn": self.srn,
            "name": self.name,
            "category": self.category,
            "location": self.location,
            "date": self.date,
            "description": self.description,
            "status": self.status,
            "claim_details": None,
        }


class LostItem(CampusItem):
    def __init__(self, item_id: str, student_name: str, srn: str, name: str,
                 category: str, location: str, date: str, description: str) -> None:
        super().__init__(item_id, student_name, srn, name, category, location, date, description, "Pending")


class FoundItem(CampusItem):
    def __init__(self, item_id: str, student_name: str, srn: str, name: str,
                 category: str, location: str, date: str, description: str, returned_to: str = "") -> None:
        super().__init__(item_id, student_name, srn, name, category, location, date, description, "Available")
        self.returned_to = returned_to

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["returned_to"] = self.returned_to
        return data


def find_record_by_id(
    data: dict[str, list[dict[str, Any]]], item_id: str
) -> tuple[str | None, dict[str, Any] | None]:
    target = item_id.strip().upper()
    for record in data["lost"]:
        if str(record.get("id", "")).upper() == target:
            return "lost", record
    for record in data["found"]:
        if str(record.get("id", "")).upper() == target:
            return "found", record
    return None, None


def print_item_details(record_type: str, item: dict[str, Any]) -> None:
    print(f"\nItem ID:       {item.get('id')} ({record_type.capitalize()})")
    print(f"Name:          {item.get('name')}")
    print(f"Category:      {item.get('category')}")
    print(f"Location:      {item.get('location')}")
    if record_type == "found" and item.get("returned_to"):
        print(f"Returned To:   {item.get('returned_to')}")
    print(f"Date:          {item.get('date')}")
    print(f"Status:        {item.get('status')}")
    reporter_label = "Reported By" if record_type == "lost" else "Found By"
    print(f"{reporter_label}:   {item.get('student_name')} ({item.get('srn')})")
    print(f"Description:   {item.get('description')}")

    claim = item.get("claim_details")
    if isinstance(claim, dict):
        print(f"Claimed By:    {claim.get('claimer_name')} ({claim.get('claimer_srn')})")
        print(f"Claimed On:    {claim.get('claimed_at')}")
        if claim.get("returned_to"):
            print(f"Handed Over:   {claim.get('returned_to')}")
        if claim.get("proof"):
            print(f"Claim Proof:   {claim.get('proof')}")


def check_item_details(data: dict[str, list[dict[str, Any]]]) -> None:
    print("\n--- CHECK ITEM DETAILS ---")
    item_id = prompt_non_empty("Enter Item ID (e.g., L101 or F101)")
    record_type, item = find_record_by_id(data, item_id)
    if item is None or record_type is None:
        print(f"No item found with ID '{item_id.upper()}'.")
        return
    print_item_details(record_type, item)


def claim_item(data: dict[str, list[dict[str, Any]]]) -> None:
    print("\n--- CLAIM AN ITEM ---")
    item_id = prompt_non_empty("Enter Item ID to claim (e.g., F101 or L101)")
    record_type, item = find_record_by_id(data, item_id)
    if item is None or record_type is None:
        print(f"No item found with ID '{item_id.upper()}'.")
        return

    print_item_details(record_type, item)
    status = str(item.get("status", "")).lower()
    if status == "claimed":
        print("\nThis item has already been claimed.")
        return

    claimer_name = prompt_non_empty("\nEnter Claimant Name")
    claimer_srn = prompt_srn()
    proof = prompt_non_empty("Enter Verification / Ownership Proof")
    returned_to = input("Returned / Handed Over At (optional): ").strip() or item.get("returned_to", "")

    confirm = input(f"Confirm claiming {item['id']} ({item['name']})? (y/n): ").strip().lower()
    if confirm != "y":
        print("Claim cancelled.")
        return

    item["status"] = "Claimed"
    item["claim_details"] = {
        "claimer_name": claimer_name,
        "claimer_srn": claimer_srn,
        "proof": proof,
        "returned_to": returned_to,
        "claimed_at": datetime.now().strftime("%d-%m-%Y %H:%M"),
    }

    if record_type == "found":
        for lost_item in data["lost"]:
            if (
                str(lost_item.get("srn", "")).upper() == claimer_srn
                and str(lost_item.get("status", "")).lower() == "pending"
                and lost_item.get("category") == item.get("category")
            ):
                lost_item["status"] = "Claimed"
                lost_item["claim_details"] = {
                    "matched_found_id": item["id"],
                    "claimer_name": claimer_name,
                    "claimer_srn": claimer_srn,
                    "proof": proof,
                    "returned_to": returned_to,
                    "claimed_at": item["claim_details"]["claimed_at"],
                }
                print(f"Linked lost report {lost_item['id']} also updated to Claimed.")

    save_records(data)
    print(f"\nItem {item['id']} marked as Claimed successfully!")


def view_all_items(data: dict[str, list[dict[str, Any]]]) -> None:
    combined = [("LOST", item) for item in data["lost"]] + [("FOUND", item) for item in data["found"]]
    print("\n========= ALL ITEMS (LOST & FOUND) =========")
    if not combined:
        print("No records found.")
        return
    print(f"{'TYPE':<6} {'ID':<6} {'ITEM NAME':<22} {'LOCATION':<16} {'STATUS':<10}")
    print("-" * 66)
    for kind, item in combined:
        print(
            f"{kind:<6} {item['id']:<6} {str(item['name'])[:22]:<22} "
            f"{str(item['location'])[:16]:<16} {str(item['status']):<10}"
        )
    print(f"\nTotal Items: {len(combined)} (Lost: {len(data['lost'])}, Found: {len(data['found'])})")


def report_lost_item(data: dict[str, list[dict[str, Any]]]) -> None:
    print("\n--- REPORT LOST ITEM ---")
    student_name = prompt_non_empty("Enter Student Name")
    srn = prompt_srn()
    name = prompt_non_empty("Enter Item Name")
    category = prompt_category()
    location = prompt_non_empty("Enter Last Seen Location")
    date = prompt_date("Enter Date Lost")
    description = prompt_non_empty("Enter Description")

    item_id = generate_item_id(data["lost"], "L")
    item = LostItem(item_id, student_name, srn, name, category, location, date, description)
    data["lost"].append(item.to_dict())
    save_records(data)

    print("\nLost item reported successfully!")
    print(f"Lost Item ID: {item.item_id}")
    print(f"Status: {item.status}")


def report_found_item(data: dict[str, list[dict[str, Any]]]) -> None:
    print("\n--- REPORT FOUND ITEM ---")
    finder_name = prompt_non_empty("Enter Finder Name")
    srn = prompt_srn()
    name = prompt_non_empty("Enter Item Name")
    category = prompt_category()
    location = prompt_non_empty("Enter Found Location")
    returned_to = prompt_non_empty("Returned To / Drop-off Location (e.g., Library Front Desk)")
    date = prompt_date("Enter Date Found")
    description = prompt_non_empty("Enter Description")

    item_id = generate_item_id(data["found"], "F")
    item = FoundItem(item_id, finder_name, srn, name, category, location, date, description, returned_to)
    data["found"].append(item.to_dict())
    save_records(data)

    print("\nFound item reported successfully!")
    print(f"Found Item ID: {item.item_id}")
    print(f"Status: {item.status}")


def search_items(data: dict[str, list[dict[str, Any]]]) -> None:
    print("\n--- SEARCH ITEM ---")
    query = prompt_non_empty("Enter item name, category, location, or keyword").lower()
    pattern = re.compile(re.escape(query), re.IGNORECASE)

    combined = list(zip(data["lost"], ["Lost"] * len(data["lost"]))) + list(
        zip(data["found"], ["Found"] * len(data["found"]))
    )
    matches = [
        (item, kind)
        for item, kind in combined
        if any(
            pattern.search(str(item.get(field, "")))
            for field in ("name", "category", "location", "returned_to", "description", "id", "status")
        )
    ]

    print("\nSearch Results:")
    if not matches:
        print("No matching items found.")
        return

    for idx, (item, kind) in enumerate(matches, start=1):
        print(f"{idx}. Item ID: {item['id']} ({kind})")
        print(f"   Item Name: {item['name']}")
        print(f"   Category: {item['category']}")
        print(f"   Location: {item['location']}")
        if kind == "Found" and item.get("returned_to"):
            print(f"   Returned To: {item['returned_to']}")
        print(f"   Status: {item['status']}")


def view_items_table(items: list[dict[str, Any]], title: str, total_label: str) -> None:
    print(f"\n========= {title} =========")
    if not items:
        print("No records found.")
        return
    print(f"{'ID':<6} {'ITEM NAME':<22} {'LOCATION':<16} {'STATUS':<10}")
    print("-" * 58)
    for item in items:
        print(f"{item['id']:<6} {str(item['name'])[:22]:<22} {str(item['location'])[:16]:<16} {str(item['status']):<10}")
    print(f"\n{total_label}: {len(items)}")


def find_possible_matches(data: dict[str, list[dict[str, Any]]]) -> None:
    print("\n--- POSSIBLE MATCHES ---")
    lost_items = data["lost"]
    found_items = data["found"]
    if not lost_items or not found_items:
        print("Need both lost and found items to compute matches.")
        return

    scored_pairs = []
    for lost_item in lost_items:
        for found_item in found_items:
            score, reasons = compute_match_score(lost_item, found_item)
            if score >= 35:
                scored_pairs.append((score, lost_item, found_item, reasons))

    scored_pairs.sort(key=lambda x: x[0], reverse=True)
    if not scored_pairs:
        print("No strong candidate matches found.")
        return

    for idx, (score, lost_item, found_item, reasons) in enumerate(scored_pairs, start=1):
        reason_text = "; ".join(reasons) if reasons else "general similarity"
        print(
            f"{idx}. [{score}%] {lost_item['id']} ({lost_item['name']}) <-> "
            f"{found_item['id']} ({found_item['name']}) | {reason_text}"
        )


def view_summary_report(data: dict[str, list[dict[str, Any]]]) -> None:
    lost_items = data["lost"]
    found_items = data["found"]
    candidate_matches = 0
    for lost_item in lost_items:
        for found_item in found_items:
            score, _ = compute_match_score(lost_item, found_item)
            if score >= 35:
                candidate_matches += 1

    pending_lost = sum(1 for item in lost_items if item.get("status") == "Pending")
    claimed_lost = sum(1 for item in lost_items if item.get("status") == "Claimed")
    available_found = sum(1 for item in found_items if item.get("status") == "Available")
    claimed_found = sum(1 for item in found_items if item.get("status") == "Claimed")

    print("\n--- SUMMARY REPORT ---")
    print(f"Total Lost Items:      {len(lost_items)} (Pending: {pending_lost}, Claimed: {claimed_lost})")
    print(f"Total Found Items:     {len(found_items)} (Available: {available_found}, Claimed: {claimed_found})")
    print(f"Total All Items:       {len(lost_items) + len(found_items)}")
    print(f"Candidate Match Pairs: {candidate_matches}")


def main() -> None:
    data = load_records()
    while True:
        print("\nSMART CAMPUS")
        print("Lost & Found Management System")
        print("Welcome to Campus Lost & Found Portal\n")
        print("--------- MAIN MENU ---------")
        print("1. Report a Lost Item")
        print("2. Report a Found Item")
        print("3. Search for an Item")
        print("4. View All Lost Items")
        print("5. View All Found Items")
        print("6. View All Items (Lost & Found)")
        print("7. Check Item Details (by ID)")
        print("8. Claim an Item")
        print("9. Find Possible Matches")
        print("10. View Summary Report")
        print("11. Exit")

        choice = input("\nEnter your choice: ").strip()
        if choice == "1":
            report_lost_item(data)
        elif choice == "2":
            report_found_item(data)
        elif choice == "3":
            search_items(data)
        elif choice == "4":
            view_items_table(data["lost"], "LOST ITEMS", "Total Lost Items")
        elif choice == "5":
            view_items_table(data["found"], "FOUND ITEMS", "Total Found Items")
        elif choice == "6":
            view_all_items(data)
        elif choice == "7":
            check_item_details(data)
        elif choice == "8":
            claim_item(data)
        elif choice == "9":
            find_possible_matches(data)
        elif choice == "10":
            view_summary_report(data)
        elif choice == "11":
            save_records(data)
            print("Exiting. Records saved.")
            break
        else:
            print("Invalid choice. Please select 1-11.")


if __name__ == "__main__":
    main()
