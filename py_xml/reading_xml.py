import xml.etree.ElementTree as ET
from pathlib import Path
import json

BASE_DIR = Path(__file__).resolve().parent.parent

PATIENTS_PATH = BASE_DIR / "data" / "pacienti.xml"
DOCUMENTS_PATH = BASE_DIR / "data" / "dokumenti.xml"
MEASUREMENTS_PATH = BASE_DIR / "data" / "meritve.xml"

def validate_relationships(patients, documents, measurements):
    patient_ids = {p["id"] for p in patients}
    document_ids = {d["id"] for d in documents}

    for document in documents:
        if document["pacientId"] not in patient_ids:
            raise ValueError(
                f"Document {document['id']}: "
                f"patient {document['pacientId']} does not exist."
            )

    for measurement in measurements:
        if measurement["dokumentId"] not in document_ids:
            raise ValueError(
                f"Measurement {measurement['id']}: "
                f"document {measurement['dokumentId']} does not exist."
            )


def load_patients(path):
    tree = ET.parse(path)
    root = tree.getroot()

    patients = []
    seen_ids = set() # Track IDs already seen.

    for element in root.findall('pacient'):
        patient_id = element.get("id")

        if patient_id in seen_ids:
            raise ValueError(f"Duplicate patient ID: {patient_id}")

        seen_ids.add(patient_id)

        patient = {
            "id": element.get("id"),
            "ime": element.findtext("ime"),
            "priimek": element.findtext("priimek"),
            "datumRojstva": element.findtext("datumRojstva")
        }
        patients.append(patient)

    return patients




def load_documents(path):
    tree = ET.parse(path)
    root = tree.getroot()

    documents = []
    seen_ids = set()

    for element in root.findall('dokument'):

        document_id = element.get("id")

        if document_id in seen_ids:
            raise ValueError(f"Duplicate document ID: {document_id}")

        seen_ids.add(document_id)

        document = {
            "id": element.get("id"),
            "pacientId": element.get("pacientId"),
            "naziv": element.findtext("naziv"),
            "vrsta": element.findtext("vrsta"),
            "datum": element.findtext("datum")
        }
        documents.append(document)

    return documents



def load_measurements(path):
    tree = ET.parse(path)
    root = tree.getroot()

    measurements = []
    seen_ids = set()


    for element in root.findall('meritev'):
        measurement_id  = element.get("id")
        if measurement_id in seen_ids:
            raise ValueError(f"Duplicate measurement ID: {measurement_id}")

        seen_ids.add(measurement_id)
        
        measurement = {
            "id": element.get("id"),
            "dokumentId": element.get("dokumentId"),
            "naziv": element.findtext("naziv"),
            "vrednost": element.findtext("vrednost"),
            "enota": element.findtext("enota"),
            "stran": element.findtext("stran")

        }
        measurements.append(measurement)

    return measurements

def link_records(patients, documents, measurements):
    patients_by_id = {
        patient["id"]: patient   # Index each patient by ID.
        for patient in patients
    }    
    documents_by_id = {
        document["id"]:document
        for document in documents
    }

    results = []

    for measurement in measurements:
        document = documents_by_id[measurement["dokumentId"]]  # Look up the document referenced by this measurement.
        patient = patients_by_id[document["pacientId"]]

        result = {
            "pacientId": patient["id"],
            "ime": patient["ime"],
            "priimek": patient["priimek"],
            "dokumentId": document["id"],
            "dokumentNaziv": document["naziv"],
            "datum": document["datum"],
            "meritevId": measurement["id"],
            "naziv": measurement["naziv"],
            "vrednost": measurement["vrednost"],
            "enota": measurement["enota"],
            "stran": measurement["stran"]
        }

        results.append(result)

    return results

def filter_by_patient(linked_records, patient_id):
    filtered_records = []

    for record in linked_records:
        if record["pacientId"] == patient_id:
            filtered_records.append(record)
    return filtered_records

def filter_incomplete(linked_records):
    filtered_records = []

    for record in linked_records:
        if not record['vrednost'] or not record['enota']:
            filtered_records.append(record)
    return filtered_records
    




def export_json(records, path):
    with open(path, "w", encoding='utf-8') as file:
        json.dump(records, file, ensure_ascii=False, indent=4)

def export_xml(records, path):
    root = ET.Element("meritve")

    for record in records:
        measurement = ET.SubElement(
            root, "meritev", id=record["meritevId"]
        )

        for key, value in record.items():
            if key == "meritevId":
                continue

            field = ET.SubElement(measurement, key)
            field.text = "" if value is None else str(value)

    ET.indent(root, space="    ")

    tree = ET.ElementTree(root)
    tree.write(
        path,
        encoding="utf-8",
        xml_declaration=True
    )



def main():
    patients = load_patients(PATIENTS_PATH)
    documents = load_documents(DOCUMENTS_PATH)
    measurements = load_measurements(MEASUREMENTS_PATH)
    validate_relationships(patients, documents, measurements)

    linked_records = link_records(patients, documents, measurements)
    # print(linked_records[0])




    # for patient in patients:
    #     print(f"Patient: {patient}\n")

    # for doc in documents:
    #     print(f"Document: {doc} \n")

    # for measurement in measurements:
    #     print(f"Measurement: {measurement} \n")

    print("1 - Measurements for a selected patient")
    print("2 - Measurements with a missing value or unit")

    choice = input("Choose a filter (1/2): ").strip()
    if choice == '1':
        patient_id = input("Enter the patient ID: ").strip().upper()
        filtered_records = filter_by_patient(linked_records, patient_id)
    elif choice == '2':
        filtered_records = filter_incomplete(linked_records)
    else:
        raise SystemExit("Invalid selection.")

    for record in filtered_records:
        print(record)

    if not filtered_records:
        print("No measurements found for the selected patient.")

    export_json(filtered_records, BASE_DIR / "filtered" / "filtrirano.json")
    export_xml(filtered_records, BASE_DIR / "filtered" / "filtrirano.xml")


if __name__ == "__main__":
    main()
