import pandas as pd
import json
import os

def extract_ignou_data(file_path):
    print(f"Extracting data from {file_path}...")
    try:
        # Load summary data
        df_summary = pd.read_excel(file_path, sheet_name='Student Summary', skiprows=1)
        # Load detailed results from Sheet 1
        df_details = pd.read_excel(file_path, sheet_name='Grade Card Results', skiprows=2)
        
        # Exact column names as per 'Student Summary' sheet
        name_col = 'Student Name'
        enroll_col = 'Enrollment No'
        prog_col = 'Programme'
        cgpa_col = 'CGPA'

        # Exact column names as per 'Grade Card Results' sheet for details
        detail_cols = ['Course Code', 'Final Marks', 'Status']

        results = []
        students = df_summary.dropna(subset=[enroll_col])
        
        for _, row in students.iterrows():
            enroll_no = str(row.get(enroll_col, '000'))
            
            # Extract real CGPA
            val = row.get(cgpa_col, 0)
            try:
                cgpa = float(val) if val != '' else 0.0
            except:
                cgpa = 0.0

            # Get details for this student from Sheet 1
            student_details = df_details[df_details['Enrollment No'].astype(str) == enroll_no]
            details_list = []
            for _, d_row in student_details.iterrows():
                details_list.append({
                    "course": str(d_row.get('Course Code', '')),
                    "marks": str(d_row.get('Final Marks', '')),
                    "status": str(d_row.get('Status', ''))
                })

            results.append({
                "name": str(row.get(name_col, 'Anonymous')),
                "enrollment": enroll_no,
                "programme": str(row.get(prog_col, 'GENERAL')),
                "cgpa": cgpa,
                "details": details_list
            })
            
        # Sort by CGPA descending
        results.sort(key=lambda x: x['cgpa'], reverse=True)
        
        with open('data.json', 'w') as f:
            json.dump(results, f, indent=4)
        print(f"Successfully exported {len(results)} students with details to data.json")
        
    except Exception as e:
        print(f"Error during extraction: {e}")

if __name__ == "__main__":
    target_excel = "/Users/prashant/Desktop/lets see/IGNOU_Results.xlsx"
    if os.path.exists(target_excel):
        extract_ignou_data(target_excel)
    else:
        print(f"Source file not found at {target_excel}")
