import pandas as pd
import re
import chardet
import csv
import io

def _read_file_bytes(file_input):
    """Read raw bytes from a path or a Streamlit UploadedFile."""
    if hasattr(file_input, "getvalue"):
        return file_input.getvalue()
    with open(file_input, "rb") as f:
        return f.read()


def detect_encoding(file_input):
    """Detect the encoding of a file path or uploaded file."""
    result = chardet.detect(_read_file_bytes(file_input))
    return result["encoding"], result["confidence"]


def read_streamlit_csv_file(file_input, encoding='utf-8'):
    """
    Universal function to read CSV files from Streamlit uploaded file
    
    Args:
        file_input: Either a Streamlit UploadedFile object or a string path
        encoding: encoding used to open the csv file
        
    Returns:
        List of lists containing the CSV data
    """

    text_io = io.StringIO(file_input.getvalue().decode(encoding))
    reader = csv.reader(text_io, delimiter=';')
    csv_data = list(reader)

    return csv_data

def write_streamlit_csv_file(csv_data, delimiter=';', encoding='utf-8'):
    """
    Universal function to write CSV files to either:
    1. A downloadable file in Streamlit
    2. A local file path
    
    Args:
        csv_data: List of lists containing the CSV data
        output_destination: Either 'streamlit' or a string file path
        delimiter: CSV delimiter (default ';')
        encoding: File encoding (default 'utf-8')
        
    Returns:
        For Streamlit: returns the CSV data as bytes for download
        For local file: returns True if successful, False otherwise
    """
    if not csv_data:
        return None
        
    # Create CSV string from data
    output = io.StringIO()
    writer = csv.writer(output, delimiter=delimiter)
    writer.writerows(csv_data)
    csv_string = output.getvalue()
    return csv_string.encode(encoding)

def _looks_like_eurobank_csv(df):
    """Heuristic: Eurobank exports have 5 data cols and Greek headers."""
    if df is None or df.empty:
        return False
    df = df.dropna(axis=1, how="all")
    if len(df.columns) not in (5, 6):
        return False
    first_col = str(df.columns[0]).upper()
    return "ΗΜ" in first_col or "HM/" in first_col or "Ημ" in first_col


def read_csv_with_proper_encoding(file_input, sep=";"):
    """Read a CSV file, trying Greek-friendly encodings before chardet."""
    raw_bytes = _read_file_bytes(file_input)
    detected_encoding, confidence = detect_encoding(file_input)
    print(f"Detected encoding: {detected_encoding} with confidence: {confidence}")

    encodings_to_try = [
        "ISO-8859-7",
        "Windows-1253",
        "CP1253",
        "utf-8-sig",
        "utf-8",
        "ISO-8859-1",
        detected_encoding,
    ]
    seen = set()
    ordered_encodings = []
    for enc in encodings_to_try:
        if enc and enc not in seen:
            seen.add(enc)
            ordered_encodings.append(enc)

    best_df = None
    best_enc = None
    for enc in ordered_encodings:
        try:
            text_io = io.StringIO(raw_bytes.decode(enc))
            df = pd.read_csv(text_io, sep=sep)
            if _looks_like_eurobank_csv(df):
                print(f"Successfully read with encoding: {enc}")
                return df, enc
            if best_df is None:
                best_df, best_enc = df, enc
        except UnicodeDecodeError:
            print(f"Failed to read with encoding: {enc}")
        except Exception as e:
            print(f"Other error with encoding {enc}: {str(e)}")

    if best_df is not None:
        print(f"Falling back to encoding: {best_enc}")
        return best_df, best_enc

    for enc in ordered_encodings:
        try:
            text_io = io.StringIO(raw_bytes.decode(enc))
            data = list(csv.reader(text_io, delimiter=sep))
            print(f"Successfully read with encoding: {enc} using csv module")
            return data, enc
        except UnicodeDecodeError:
            print(f"Failed to read with encoding: {enc} using csv module")
        except Exception as e:
            print(f"Other error with encoding {enc}: {str(e)}")

    return None, None

# If you need to write the files back with a specific encoding:
def write_csv_with_encoding(data, file_path, encoding='utf-8'):
    """Write data to a CSV file with the specified encoding."""
    if isinstance(data, pd.DataFrame):
        data.to_csv(file_path, encoding=encoding, sep=';', index=False)
    else:  # Assuming list of lists
        with open(file_path, 'w', encoding=encoding, newline='') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerows(data)
    print(f"Successfully wrote to {file_path} with encoding {encoding}")

def fix_date_name_in_csv(column_name):
    if str.strip(column_name) == 'Ημερομηνία':
        return 'Ημ/νία'

def to_snake_case(name):
    name = str(name).replace(" ", "_")
    name = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
    name = re.sub('__([A-Z])', r'_\1', name)
    name = re.sub('([a-z0-9])([A-Z])', r'\1_\2', name)
    return name.lower()


def curate_csv_file(df):
    # Drop empty trailing columns (e.g. extra semicolon at end of header row)
    df = df.dropna(axis=1, how="all")
    df = df.loc[:, ~df.columns.astype(str).str.match(r"^Unnamed:\s*\d+$", na=False)]

    eurobank_columns = [
        "transaction date",
        "value date",
        "description",
        "amount",
        "balance",
    ]
    if len(df.columns) != len(eurobank_columns):
        raise ValueError(
            f"Expected {len(eurobank_columns)} columns, got {len(df.columns)}: "
            f"{list(df.columns)}"
        )

    # Rename Columns
    df.columns = eurobank_columns
    # Keep only rows with transaction date
    df = df.loc[df['transaction date'].dropna().index]
    # Keep only columns of interest
    df = df[['transaction date', 'description', 'amount']]
    # Fix amount columns
    df['amount_fix'] = df['amount'].apply(lambda x: float(str(x).replace(".","").replace(",",".")))
    # Fix transaction date
    df['transaction date_fix'] = pd.to_datetime(df['transaction date'], dayfirst = True , format="%d/%m/%Y")
    df_final = df[['transaction date_fix', 'description', 'amount_fix']]
    return df_final.rename(columns= {'transaction date_fix': 'transaction date', 'amount_fix': 'amount'})

def curate_csv_file_generic(df, filename = None, break_by_column = None, fix_amount_with_dots = False, export_each_csv = True):
    # Read file
    # df = pd.read_csv(file_name, sep=";", encoding= "ISO-8859-7")
    if filename is None:
        filename = 'bank_transactions'
    # Original Columns to keep
    # Rename Columns
    df.rename(columns={"Date": "transaction date", "Billed Date": "value date", "Merchant Doing Business As":"description", "Amount":"amount"},  inplace=True)
    # Original Columns to keep
    cols_to_keep = ['transaction date', 'description', 'amount', 'value date']
    # Keep only rows with transaction date
    df = df.loc[df['transaction date'].dropna().index]
    # Fix amount columns
    if fix_amount_with_dots:
        df['amount'] = df['amount'].apply(lambda x: float(str(x).replace(".","").replace(",",".")))
    
    # Fix transaction date
    df['transaction date'] = pd.to_datetime(df['transaction date'], format="%Y/%m/%d")
    df['transaction date'] = df['transaction date'].dt.strftime('%d-%m-%Y')
    df_finals = list()
    csv_names = list()
    if break_by_column is not None:
        # Keep only columns of interest
        cols_to_keep.append(break_by_column)
        unique_values = list(sorted(df[break_by_column].unique()))
        for unique_val in unique_values:
            mask_unique_val = df[break_by_column] == unique_val
            df_final = df.loc[mask_unique_val, cols_to_keep].copy()
            csv_name = unique_val+'.csv'
            csv_names.append(csv_name)
            if export_each_csv:
                df_final.to_csv(csv_name)
            df_finals.append(df_final)
    else:
        # Keep only columns of interest
        df_final = df[cols_to_keep].copy()
        df_finals.append(df_final)
        csv_name = filename+'.csv'
        csv_names.append(csv_name)
    return df_finals, csv_names

def input_to_output_multiple_csv(file, filename):
    out_files, csv_names = curate_csv_file_generic(file, filename, break_by_column = 'Card Member Name', fix_amount_with_dots = False, export_each_csv = False)
    return out_files, csv_names

def input_to_output_csv(file):
    out_file = curate_csv_file(file)
    return out_file


def alphabank_csv_preprocessing(csv_data):
    csv_data[1][0] = fix_date_name_in_csv(csv_data[1][0])
    csv_data[5][1] = fix_date_name_in_csv(csv_data[5][1])
    csv_data.pop(4)
    return csv_data

def peiraios_xlsx_preprocessing(df):
    if len(df.columns) == 7:
        df['Unnamed: 7'] = None
        df['Unnamed: 8'] = None
        df.loc[4, 'Unnamed: 7'] = 'Προοδευτικό Λογιστικό Υπόλοιπο'
        df.loc[4, 'Unnamed: 8'] = 'Νόμισμα'
    return df.drop(df.columns[3], axis=1)

def nbg_xlsx_preprocessing(df):
    df_cols_to_export = ['Α/Α Συναλλαγής',
        'Ημερομηνία',
        'Ώρα',
        'Valeur',
        'Κατάστημα',
        'Κατηγορία συναλλαγής',
        'Είδος εργασίας',
        'Ποσό συναλλαγής',
        'Ποσό εντολής',
        'Νόμισμα',
        'Χρέωση / Πίστωση',
        'Ισοτιμία',
        'Περιγραφή',
        'Λογιστικό Υπόλοιπο']
    # Remove first 3 columns
    df= df.drop(df.columns[0:3], axis=1)

    # Replace values in column 'Χρέωση / Πίστωση':  'X' -> 'Χρέωση' , 'Π' -> 'Πίστωση'
    dict_to_replace = {'Χ':'Χρέωση', 'Π': 'Πίστωση'}
    df['Χρέωση / Πίστωση'] = df['Χρέωση / Πίστωση'].replace(dict_to_replace)

    # Transform Values in column 'Ποσό'
    def fix_amount_sign(row):
        if row['Χρέωση / Πίστωση'] == 'Χρέωση':
            row['Ποσό'] = -1 * row['Ποσό']
        else:
            row['Ποσό'] = row['Ποσό']
        return row

    df = df.apply(fix_amount_sign, axis=1)

    # Rename columns
    dict_to_col_rename = {'Συναλλαγή':'Κατηγορία συναλλαγής', 'Ποσό': 'Ποσό συναλλαγής'}
    df.rename(columns=dict_to_col_rename, inplace = True)

    # Duplicate columns 
    df['Ποσό εντολής'] = df['Ποσό συναλλαγής']

    # Create empty columns
    df['Ισοτιμία'] = None
    df['Είδος εργασίας'] = None

    return df[df_cols_to_export]

def check_and_replace_str(x):
    if isinstance(x, str):
        return x.replace(' EUR','')
    else:
        return x

def optima_xlsx_preprocessing(df):
    df['Unnamed: 3'] = df['Unnamed: 3'].apply(lambda x: check_and_replace_str(x))
    return df