import { Routes } from '@angular/router';
import { LstmComponent } from './components/lstm/lstm.component';
import { KanComponent } from './components/kan/kan.component';

export const routes: Routes = [
  { path: 'lstm', component: LstmComponent },
  { path: 'kan', component: KanComponent },
  { path: '', redirectTo: '', pathMatch: 'full' }
];
