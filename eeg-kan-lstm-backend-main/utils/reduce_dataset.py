#!/usr/bin/env python3
"""
Script to reduce the EEG dataset by taking N first rows from each class.
"""
import pandas as pd


def reduce_dataset(input_file, output_file, n_rows_per_class):
    df = pd.read_csv(input_file)

    reduced_dfs = []
    for class_label in sorted(df['target'].unique()):
        class_df = df[df['target'] == class_label].head(n_rows_per_class)
        reduced_dfs.append(class_df)
        print(f"Class {class_label}: took {len(class_df)} rows")

    reduced_df = pd.concat(reduced_dfs, ignore_index=True)
    reduced_df.to_csv(output_file, index=False)

    print(reduced_df['target'].value_counts().sort_index())


reduce_dataset("full_eeg_dataset.csv", "data.csv", 1000)
