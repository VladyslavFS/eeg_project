from sklearn.preprocessing import StandardScaler
import pandas as pd
import numpy as np

def preprocess_data(data):
    df = data.copy()

    if 'hh:mm:ss.mmm' in df.columns:
        df = df.drop(columns=['hh:mm:ss.mmm'])

    df = df.dropna()

    X = df.drop(columns=['target'])
    y = df['target'].values

    X = X.apply(pd.to_numeric, errors='coerce')

    X = X.dropna(axis=1, how='all')

    mask = ~X.isna().any(axis=1)
    X = X[mask]
    y = y[mask]

    X = X.astype(np.float32)

    df_combined = X.copy()
    df_combined['target'] = y
    
    grouped = df_combined.groupby('target')
    
    min_size = min(len(group) for _, group in grouped)
    
    resampled_groups = []
    
    for target_value, group in grouped:
        resampled_groups.append(group.iloc[:min_size])
    
    df_resampled = pd.concat(resampled_groups, ignore_index=True)
    
    X_resampled = df_resampled.drop(columns=['target'])
    y_resampled = df_resampled['target'].values

    scaler = StandardScaler()
    
    X_scaled = pd.DataFrame(
        scaler.fit_transform(X_resampled),
        columns=X_resampled.columns
    )

    return X_scaled, y_resampled, scaler