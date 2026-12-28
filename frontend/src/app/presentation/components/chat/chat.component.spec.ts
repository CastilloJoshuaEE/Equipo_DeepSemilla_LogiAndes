import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';
import { ChatService } from '../../../application/chat.service';
import { ChatComponent } from './chat.component';

describe('ChatComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: {} }],
  }));

  it('no envía un mensaje vacío', async () => {
    const fixture = TestBed.createComponent(ChatComponent);
    const element: HTMLElement = fixture.nativeElement;
    await fixture.whenStable();
    element.querySelector<HTMLButtonElement>('button.primary')!.click();
    expect(TestBed.inject(ChatService).messages()).toEqual([]);
  });
});
