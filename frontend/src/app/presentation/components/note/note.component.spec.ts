import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';
import { NoteService } from '../../../application/note.service';
import { NoteComponent } from './note.component';

describe('NoteComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: { readNote: async () => ({ valida: false, motivo_rechazo: 'Falta la cantidad' }) } }],
  }));

  it('muestra el motivo de rechazo', async () => {
    const fixture = TestBed.createComponent(NoteComponent);
    const element: HTMLElement = fixture.nativeElement;
    await TestBed.inject(NoteService).analyze();
    await fixture.whenStable();
    expect(element.textContent).toContain('Falta la cantidad');
  });
});
