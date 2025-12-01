import { Injectable } from '@angular/core';
import { initializeApp, FirebaseApp } from 'firebase/app';
import { getDatabase, Database, ref, onValue, off, DatabaseReference } from 'firebase/database';
import { Observable } from 'rxjs';
import { KanJobStatus } from '../models/kan.models';

@Injectable({
  providedIn: 'root'
})
export class FirebaseService {
  private app: FirebaseApp;
  private database: Database;

  constructor() {
    // Firebase configuration - TODO: Replace with your actual Firebase config
    const firebaseConfig = {
      authDomain: 'eegkanlstm.firebaseapp.com',
      databaseURL: 'https://eegkanlstm-default-rtdb.europe-west1.firebasedatabase.app/',
      projectId: 'eegkanlstm',
      appId: 'eegkanlstm'
    };

    this.app = initializeApp(firebaseConfig);
    this.database = getDatabase(this.app);
  }

  /**
   * Subscribe to real-time updates for a job by its ID
   * @param jobId The job ID to monitor
   * @param jobIdPrefix The prefix for the Firebase path (e.g., 'kan-train/' or 'lstm-train/')
   * @returns Observable that emits job status updates
   */
  subscribeToJob(jobId: string, jobIdPrefix: string): Observable<KanJobStatus> {
    return new Observable<KanJobStatus>((observer) => {
      const jobRef: DatabaseReference = ref(this.database, jobIdPrefix + jobId);

      // Set up Firebase listener
      const unsubscribe = onValue(
        jobRef,
        (snapshot) => {
          const data = snapshot.val();
          if (data) {
            observer.next(data as KanJobStatus);
          }
        },
        (error) => {
          observer.error(error);
        }
      );

      // Cleanup function automatically called when Observable is unsubscribed
      return () => {
        off(jobRef);
      };
    });
  }
}
