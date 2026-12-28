import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';

import { MarkdownComponent } from './markdown.component';

describe('MarkdownComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: {} }],
  }));

  it('convierte negritas y elimina scripts', async () => {
    const fixture = TestBed.createComponent(MarkdownComponent);
    const element: HTMLElement = fixture.nativeElement;
    fixture.componentRef.setInput('text', '**hola** <script>alert(1)</script>');
    await fixture.whenStable();
    expect(element.querySelector('strong')?.textContent).toBe('hola');
    expect(element.querySelector('script')).toBeNull();
  });
});
