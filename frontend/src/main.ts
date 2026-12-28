/** Punto de arranque de la aplicación Angular. */
import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { AppComponent } from './app/presentation/app.component';

bootstrapApplication(AppComponent, appConfig).catch((error) => console.error(error));
