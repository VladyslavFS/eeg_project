import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { LstmSetParamsRequest, LstmSetParamsResponse, LstmTrainResponse } from '../models/lstm.models';

@Injectable({
  providedIn: 'root'
})
export class LstmService {
  private readonly SET_PARAMS_URL = 'https://europe-central2-eegkanlstm.cloudfunctions.net/lstm-set-params';
  private readonly TRAIN_URL = 'https://europe-central2-eegkanlstm.cloudfunctions.net/lstm-train';

  constructor(private http: HttpClient) {}

  /**
   * Send LSTM configuration parameters to the backend
   */
  setParams(config: LstmSetParamsRequest): Observable<LstmSetParamsResponse> {
    return this.http.post<LstmSetParamsResponse>(this.SET_PARAMS_URL, config);
  }

  /**
   * Start LSTM training job
   */
  train(): Observable<LstmTrainResponse> {
    return this.http.post<LstmTrainResponse>(this.TRAIN_URL, {});
  }
}
