import { Injectable } from '@angular/core';
import { BehaviorSubject } from 'rxjs';

export interface TrainingState {
  isTraining: boolean;
  trainingType: 'kan' | 'lstm' | null;
  jobStatus: string | null;
  startedAt: string | null;
  elapsedTime: string;
  progressPercent: number;
}

@Injectable({
  providedIn: 'root'
})
export class TrainingStateService {
  private trainingState = new BehaviorSubject<TrainingState>({
    isTraining: false,
    trainingType: null,
    jobStatus: null,
    startedAt: null,
    elapsedTime: '00:00:00',
    progressPercent: 0
  });

  trainingState$ = this.trainingState.asObservable();

  updateTrainingState(state: Partial<TrainingState>): void {
    this.trainingState.next({
      ...this.trainingState.value,
      ...state
    });
  }

  resetTrainingState(): void {
    this.trainingState.next({
      isTraining: false,
      trainingType: null,
      jobStatus: null,
      startedAt: null,
      elapsedTime: '00:00:00',
      progressPercent: 0
    });
  }

  getTrainingState(): TrainingState {
    return this.trainingState.value;
  }
}
