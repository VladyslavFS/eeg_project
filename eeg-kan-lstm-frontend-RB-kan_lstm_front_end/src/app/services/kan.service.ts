import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { KanSetParamsRequest, KanSetParamsResponse, KanTrainResponse } from '../models/kan.models';

@Injectable({
  providedIn: 'root'
})
export class KanService {
  private readonly SET_PARAMS_URL = 'https://europe-central2-eegkanlstm.cloudfunctions.net/kan-set-params';
  private readonly TRAIN_URL = 'https://europe-central2-eegkanlstm.cloudfunctions.net/kan-train';

  constructor(private http: HttpClient) {}

  /**
   * Send KAN configuration parameters to the backend
   */
  setParams(config: KanSetParamsRequest): Observable<KanSetParamsResponse> {
    return this.http.post<KanSetParamsResponse>(this.SET_PARAMS_URL, config);
  }

  /**
   * Start KAN training job
   */
  train(): Observable<KanTrainResponse> {
    return this.http.post<KanTrainResponse>(this.TRAIN_URL, {});
  }
}
