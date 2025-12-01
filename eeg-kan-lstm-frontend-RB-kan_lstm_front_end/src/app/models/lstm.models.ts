export interface LstmLayer {
  units: number;
  activation: 'sigmoid' | 'relu' | 'tanh';
}

export interface LstmConfig {
  layers: LstmLayer[];
  dropout: number;
  epochs: number;
  batch_size: number;
  test_split_size: number;
}

export interface LstmSetParamsRequest {
  layers: LstmLayer[];
  dropout: number;
  epochs: number;
  batch_size: number;
  test_split_size: number;
}

export interface LstmSetParamsResponse {
  status: 'success' | 'error';
  message: string;
  config?: LstmConfig;
}

export interface LstmTrainResponse {
  status: 'success' | 'error';
  message: string;
  job_id?: string;
  execution_name?: string;
  firebase_path?: string;
}

export interface LstmJobStatus {
  status: string;
  message?: string;
  progress_percent?: number;
  execution_name?: string;
  firebase_path?: string;
  job_id?: string;
  started_at?: string;
  completed_at?: string;
  epoch?: number;
  total_epochs?: number;
  loss?: number;
  accuracy?: number;
  val_loss?: number;
  val_accuracy?: number;
  final_metrics?: {
    accuracy?: number;
    roc_auc?: number;
    f1_score?: number;
    precision?: number;
    [key: string]: any;
  };
  [key: string]: any;
}

export interface EpochData {
  epoch: number;
  loss: number;
  accuracy: number;
  val_loss: number;
  val_accuracy: number;
}
