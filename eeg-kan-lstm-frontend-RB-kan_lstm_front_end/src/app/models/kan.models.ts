export interface KanConfig {
  width: number[];
  grid: number;
  k: number;
  opt: 'LBFGS' | 'ADAM';
  epochs: number;
  batch_size: number;
}

export interface KanSetParamsRequest {
  width: number[];
  grid: number;
  k: number;
  opt: 'LBFGS' | 'ADAM';
  epochs: number;
  batch_size: number;
}

export interface KanSetParamsResponse {
  status: 'success' | 'error';
  message: string;
  config?: KanConfig;
}

export interface KanTrainResponse {
  status: 'success' | 'error';
  message: string;
  job_id?: string;
  execution_name?: string;
  firebase_path?: string;
}

export interface KanJobStatus {
  status: string;
  message?: string;
  progress?: number;
  execution_name?: string;
  firebase_path?: string;
  job_id?: string;
  started_at?: string;
  completed_at?: string;
  final_metrics?: {
    accuracy?: number;
    roc_auc?: number;
    f1_score?: number;
    precision?: number;
    [key: string]: any;
  };
  // Add more fields as needed based on Firebase updates
  [key: string]: any;
}
