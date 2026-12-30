/**
 * SIGEIMA — Sistema Informático de Gestão Escolar Integrada e Monitoria Académica
 * Motor Super Avançado de Geração de Documentos e Relatórios
 * 
 * Bibliotecas Oficiais Integradas:
 * - PDF: jsPDF (com jsPDF-AutoTable)
 * - XLSX: Excel.js (ExcelJS)
 * - Word (DOCX): docx.js (docx)
 * 
 * Regra Obrigatória: Em cada painel, botões de interface NÃO devem ter "js" no texto.
 * Utilizam rótulos elegantes como: "PDF", "Excel", "Word".
 */

(function (root, factory) {
  if (typeof define === 'function' && define.amd) {
    define([], factory);
  } else if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.SigeExport = factory();
  }
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Carregamento a pedido das bibliotecas pesadas (~3,5 MB): só são descarregadas
  // na primeira exportação/importação, para o painel abrir depressa.
  const LIBS = {
    pdf: { global: () => window.jspdf && window.jspdf.jsPDF && window.jspdf.jsPDF.API && window.jspdf.jsPDF.API.autoTable, src: ['/js/libs/jspdf.umd.min.js', '/js/libs/jspdf.plugin.autotable.min.js'] },
    excel: { global: () => window.ExcelJS, src: ['/js/libs/exceljs.min.js'] },
    word: { global: () => window.docx, src: ['/js/libs/docx.iife.js'] },
    html2pdf: { global: () => window.html2pdf, src: ['/js/html2pdf.bundle.min.js'] }
  };
  const scriptsEmCurso = {};
  function carregarScript(src) {
    if (!scriptsEmCurso[src]) {
      scriptsEmCurso[src] = new Promise((resolve, reject) => {
        const s = document.createElement('script');
        s.src = src;
        s.async = false;
        s.onload = () => resolve();
        s.onerror = () => { delete scriptsEmCurso[src]; s.remove(); reject(new Error('Falha ao carregar ' + src + '. Verifique a ligação.')); };
        document.head.appendChild(s);
      });
    }
    return scriptsEmCurso[src];
  }
  async function carregarLib(nome) {
    const lib = LIBS[nome];
    if (!lib || lib.global()) return;
    for (const src of lib.src) await carregarScript(src);
  }
  if (typeof window !== 'undefined') window.sigeCarregarLib = carregarLib;

  // Remove caracteres de controlo que tornam o XML do Word inválido (ficheiro «corrompido»)
  function limparTextoXml(v) {
    return String(v == null ? '' : v).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F￾￿]/g, '');
  }

  // Utilitário para descarregar Blob no navegador
  async function descarregarBlob(blob, nomeFicheiro) {
    // Carimbo da escola: pergunta sempre «Sim ou Não» antes de entregar o ficheiro (excepto painel do aluno)
    if (typeof window.carimbarBlobSeDesejado === 'function') {
      blob = await window.carimbarBlobSeDesejado(blob, nomeFicheiro);
      if (blob === null) return false;
    }
    if (window.navigator && window.navigator.msSaveOrOpenBlob) {
      window.navigator.msSaveOrOpenBlob(blob, nomeFicheiro);
      return;
    }
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.style.display = 'none';
    a.href = url;
    a.download = nomeFicheiro;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
    }, 1500);
  }

  // Obter metadados da instituição activa
  // Escola activa (a mesma que o resto do sistema usa): nunca um nome genérico inventado.
  function obterEscolaActiva() {
    try {
      /* global state */
      if (typeof state !== 'undefined' && state) {
        const e = state.escolaAtual || state.tenant || state.instituicao;
        if (e && e.nome) return e;
      }
      if (window.state) {
        const e = window.state.escolaAtual || window.state.tenant || window.state.instituicao;
        if (e && e.nome) return e;
      }
      const stored = localStorage.getItem('sige_instituicao');
      if (stored) {
        const inst = JSON.parse(stored);
        if (inst && inst.nome) return inst;
      }
    } catch (_) {}
    return null;
  }

  // dd/mm/aaaa hh:mm:ss (com segundos)
  function formatarDataHoraEmissao(d = new Date()) {
    const p = (n) => String(n).padStart(2, '0');
    return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  }

  // Obter metadados da instituição activa
  function obterMetadadosInstituicao() {
    const e = obterEscolaActiva() || {};
    const prov = (e.provincia || '').toString().trim();
    const dist = (e.distrito || '').toString().trim();
    // Só a localização da escola; «República de Moçambique | Ministério...» já consta no topo e nunca se repete.
    const localidade = [prov ? `PROVÍNCIA DE ${prov.toUpperCase()}` : '', dist ? `DISTRITO DE ${dist.toUpperCase()}` : '']
      .filter(Boolean).join(' | ');

    return {
      pais: 'REPÚBLICA DE MOÇAMBIQUE',
      ministerio: 'MINISTÉRIO DA EDUCAÇÃO E CULTURA',
      escola: (e.nome || '').toString().toUpperCase(),
      localidade: localidade,
      anoLetivo: (e.ano_letivo_ativo || String(new Date().getFullYear())),
      dataEmissao: formatarDataHoraEmissao()
    };
  }

  // Logótipo do cabeçalho: o Emblema Nacional ou o logótipo próprio, conforme definido nas Configurações da Escola.
  async function obterLogoDocumento() {
    try {
      const e = obterEscolaActiva() || {};
      const usarEmblema = e.usar_emblema_nacional !== false;
      let fonte = '/img/emblema-mocambique.png';
      const daLista = e.logo_listas; // escolha da instituição para «Listas»
      if (daLista || !usarEmblema) {
        const custom = daLista === 'img/emblema-mocambique.png' ? fonte : daLista || e.logo_base64 || e.logo_url;
        if (!custom) return null;
        fonte = /^data:|^https?:|^\//.test(custom) ? custom : `data:image/png;base64,${custom}`;
      }
      const resp = await fetch(fonte);
      if (!resp.ok) return null;
      const blob = await resp.blob();
      const buffer = await blob.arrayBuffer();
      const dataUrl = await new Promise((resolve, reject) => {
        const fr = new FileReader();
        fr.onload = () => resolve(fr.result);
        fr.onerror = reject;
        fr.readAsDataURL(blob);
      });
      const tipo = /jpe?g/i.test(blob.type) ? 'jpeg' : 'png';
      return { dataUrl, bytes: new Uint8Array(buffer), tipo };
    } catch (_) {
      return null;
    }
  }

  // Extrair colunas e linhas de um elemento <table> do DOM
  function extrairDadosTabela(tabelaOuId, opcoes = {}) {
    const tableEl = typeof tabelaOuId === 'string' ? document.getElementById(tabelaOuId) : tabelaOuId;
    if (!tableEl) return null;

    const ignorarUltimaColuna = opcoes.ignorarAcoes !== false;
    const cabecalhos = [];
    const linhas = [];

    // 1. Obter cabeçalhos
    const theadRows = tableEl.querySelectorAll('thead tr');
    if (theadRows.length > 0) {
      const ultimaLinhaThead = theadRows[theadRows.length - 1];
      const ths = ultimaLinhaThead.querySelectorAll('th, td');
      ths.forEach((th, idx) => {
        if (ignorarUltimaColuna && idx === ths.length - 1 && (th.textContent.includes('Acções') || th.textContent.includes('Ações') || th.textContent.includes('Comprovativo') || th.textContent.includes('Liquidação'))) {
          return;
        }
        cabecalhos.push(th.innerText.trim().replace(/\s+/g, ' '));
      });
    }

    // Se o thead tinha rowspan/colspan ou colunas complexas, tentar fallback
    if (cabecalhos.length === 0) {
      const primeiroTr = tableEl.querySelector('tr');
      if (primeiroTr) {
        primeiroTr.querySelectorAll('th, td').forEach((cell) => {
          cabecalhos.push(cell.innerText.trim().replace(/\s+/g, ' '));
        });
      }
    }

    // 2. Obter linhas do corpo
    const tbodyRows = tableEl.querySelectorAll('tbody tr');
    tbodyRows.forEach((tr) => {
      // Ignorar linhas de placeholder / carregamento / vazias
      if (tr.children.length === 1 && tr.children[0].getAttribute('colspan')) {
        return;
      }
      const linha = [];
      const cells = tr.querySelectorAll('td, th');
      cells.forEach((td, idx) => {
        if (ignorarUltimaColuna && idx === cells.length - 1 && (cabecalhos.length < cells.length)) {
          return;
        }
        // Limpar botões e ícones
        let texto = td.innerText.trim().replace(/\s+/g, ' ');
        linha.push(texto);
      });
      if (linha.length > 0) {
        linhas.push(linha);
      }
    });

    return { cabecalhos, linhas };
  }

  // =========================================================================
  // 1. MOTOR PDF COM jsPDF E jsPDF-AutoTable
  // =========================================================================
  async function exportarPdf({
    titulo = 'Documento Oficial',
    subtitulo = '',
    cabecalhos = [],
    linhas = [],
    orientacao = 'landscape',
    nomeFicheiro = 'Documento.pdf',
    metadadosExtras = {},
    rodapeAssinaturas = true,
    totais = []
  }) {
    await carregarLib('pdf');
    const { jsPDF } = window.jspdf || window;
    if (!jsPDF) {
      console.error('[SigeExport] jsPDF não está disponível globalmente.');
      throw new Error('A biblioteca jsPDF não foi carregada.');
    }

    const doc = new jsPDF({
      orientation: orientacao,
      unit: 'mm',
      format: 'a4'
    });

    const meta = obterMetadadosInstituicao();
    const logo = await obterLogoDocumento();
    const isLandscape = orientacao === 'landscape';
    const pageWidth = isLandscape ? 297 : 210;
    const pageHeight = isLandscape ? 210 : 297;
    const marginX = 14;
    const dy = logo ? 15 : 0; // espaço do logótipo/emblema no topo

    // Cabeçalho institucional desenhado no topo da página
    function desenharCabecalhoOficial() {
      if (logo) {
        try { doc.addImage(logo.dataUrl, logo.tipo.toUpperCase(), pageWidth / 2 - 6, 5, 12, 12); } catch (_) {}
      }
      doc.setFont('times', 'bold');
      doc.setFontSize(12);
      doc.setTextColor(20, 30, 60);
      doc.text(meta.pais, pageWidth / 2, 12 + dy, { align: 'center' });

      doc.setFont('times', 'normal');
      doc.setFontSize(12);
      doc.setTextColor(80, 80, 80);
      doc.text(meta.ministerio, pageWidth / 2, 16.5 + dy, { align: 'center' });

      doc.setFont('times', 'bold');
      doc.setFontSize(12);
      doc.setTextColor(30, 58, 138); // Navy blue oficial
      doc.text(meta.escola, pageWidth / 2, 21.5 + dy, { align: 'center' });

      let yLinha = 25.5 + dy;
      if (meta.localidade) {
        doc.setFont('times', 'italic');
        doc.setFontSize(12);
        doc.setTextColor(100, 100, 100);
        doc.text(meta.localidade, pageWidth / 2, yLinha, { align: 'center' });
        yLinha += 2;
      } else {
        yLinha -= 2;
      }

      // Linha separadora institucional
      doc.setDrawColor(30, 58, 138);
      doc.setLineWidth(0.5);
      doc.line(marginX, yLinha, pageWidth - marginX, yLinha);

      // Título do Documento
      doc.setFont('times', 'bold');
      doc.setFontSize(12);
      doc.setTextColor(15, 23, 42);
      doc.text(titulo.toUpperCase(), pageWidth / 2, yLinha + 5.5, { align: 'center' });

      // Subtítulo / Metadados da turma ou período
      if (subtitulo) {
        doc.setFont('times', 'normal');
        doc.setFontSize(12);
        doc.setTextColor(70, 70, 70);
        doc.text(subtitulo, pageWidth / 2, yLinha + 10, { align: 'center' });
      }
      return yLinha;
    }

    const yLinhaCab = desenharCabecalhoOficial();

    let startY = yLinhaCab + (subtitulo ? 13.5 : 9.5);

    // Se houver metadados adicionais em caixa (Turma, Disciplina, Professor, etc.)
    const metaKeys = Object.keys(metadadosExtras);
    if (metaKeys.length > 0) {
      doc.setFillColor(248, 250, 252);
      doc.setDrawColor(226, 232, 240);
      doc.roundedRect(marginX, startY, pageWidth - (marginX * 2), 10, 1, 1, 'FD');

      doc.setFont('times', 'normal');
      doc.setFontSize(12);
      doc.setTextColor(30, 41, 59);

      const colW = (pageWidth - (marginX * 2)) / metaKeys.length;
      metaKeys.forEach((k, i) => {
        const xPos = marginX + (i * colW) + 2;
        doc.setFont('times', 'bold');
        doc.text(`${k}: `, xPos, startY + 6.5);
        const wBold = doc.getTextWidth(`${k}: `);
        doc.setFont('times', 'normal');
        doc.text(String(metadadosExtras[k] || '-'), xPos + wBold, startY + 6.5);
      });

      startY += 14;
    }

    // Renderizar tabela principal via AutoTable
    if (cabecalhos.length > 0 && linhas.length > 0) {
      if (typeof doc.autoTable === 'function') {
        doc.autoTable({
          head: [cabecalhos],
          body: linhas,
          startY: startY,
          margin: { left: marginX, right: marginX, bottom: 25 },
          styles: {
            font: 'times',
            fontSize: 12,
            cellPadding: 2.6,
            overflow: 'linebreak',
            valign: 'middle',
            lineColor: [148, 163, 184],
            lineWidth: 0.25
          },
          tableLineColor: [30, 58, 138],
          tableLineWidth: 0.7,
          headStyles: {
            fillColor: [30, 58, 138],
            textColor: [255, 255, 255],
            fontStyle: 'bold',
            halign: 'center',
            valign: 'middle',
            fontSize: 12,
            lineColor: [201, 162, 39],
            lineWidth: 0.4
          },
          alternateRowStyles: {
            fillColor: [248, 250, 252]
          },
          didParseCell: function (data) {
            // Destaque para notas negativas (< 9.5) a vermelho
            if (data.section === 'body') {
              // Números curtos centrados; texto à esquerda
              if (/^[\d.,%\-\s/]{1,10}$/.test(String(data.cell.raw).trim())) data.cell.styles.halign = 'center';
              const val = parseFloat(String(data.cell.raw).replace(',', '.'));
              if (!isNaN(val) && val >= 0 && val < 9.5) {
                data.cell.styles.textColor = [220, 38, 38];
                data.cell.styles.fontStyle = 'bold';
              }
            }
          },
          didDrawPage: function (data) {
            // Rodapé em cada página
            const strPage = `Página ${data.pageNumber} | SIGEIMA — Sistema Informático de Gestão Escolar Integrada e Monitoria Académica`;
            doc.setFont('times', 'italic');
            doc.setFontSize(12);
            doc.setTextColor(140, 140, 140);
            doc.text(strPage, marginX, pageHeight - 13);
            doc.text(`Documento processado por computador em ${formatarDataHoraEmissao()}`, marginX, pageHeight - 7.5);
          }
        });
      }
    }

    // Resumo financeiro (totais pago / pendente / em atraso): tabela de duas colunas a seguir à tabela principal
    if (totais.length > 0 && typeof doc.autoTable === 'function') {
      const cores = { sucesso: [22, 101, 52], perigo: [185, 28, 28], aviso: [161, 98, 7] };
      const yIni = (doc.lastAutoTable && doc.lastAutoTable.finalY) ? doc.lastAutoTable.finalY + 8 : startY;
      const larguraResumo = Math.min(pageWidth - (marginX * 2), 120);
      doc.autoTable({
        head: [['RESUMO FINANCEIRO', 'Valor']],
        body: totais.map(t => [t.rotulo, t.valor]),
        startY: yIni,
        margin: { left: pageWidth - marginX - larguraResumo, right: marginX, bottom: 25 },
        tableWidth: larguraResumo,
        styles: { font: 'times', fontSize: 12, cellPadding: 2.6, overflow: 'linebreak', valign: 'middle', lineColor: [148, 163, 184], lineWidth: 0.25 },
        tableLineColor: [30, 58, 138],
        tableLineWidth: 0.7,
        headStyles: { fillColor: [30, 58, 138], textColor: [255, 255, 255], fontStyle: 'bold', halign: 'center', lineColor: [201, 162, 39], lineWidth: 0.4 },
        columnStyles: { 0: { halign: 'left' }, 1: { halign: 'right', fontStyle: 'bold' } },
        didParseCell: function (data) {
          if (data.section !== 'body') return;
          const t = totais[data.row.index];
          if (t && t.tom && cores[t.tom]) data.cell.styles.textColor = cores[t.tom];
          if (t && t.destaque) data.cell.styles.fontStyle = 'bold';
        },
        didDrawPage: function (data) {
          doc.setFont('times', 'italic');
          doc.setFontSize(12);
          doc.setTextColor(140, 140, 140);
          doc.text(`Página ${data.pageNumber} | SIGEIMA — Sistema Informático de Gestão Escolar Integrada e Monitoria Académica`, marginX, pageHeight - 13);
          doc.text(`Documento processado por computador em ${formatarDataHoraEmissao()}`, marginX, pageHeight - 7.5);
        }
      });
    }

    // Bloco de Assinaturas no final do relatório (se couber ou em nova página)
    if (rodapeAssinaturas) {
      let finalY = (doc.lastAutoTable && doc.lastAutoTable.finalY) ? doc.lastAutoTable.finalY + 14 : startY + 20;
      if (finalY + 25 > pageHeight - 15) {
        doc.addPage();
        finalY = 30;
      }

      const sigWidth = (pageWidth - (marginX * 2)) / 3;
      const sigY = finalY + 12;

      doc.setFont('times', 'normal');
      doc.setFontSize(12);
      doc.setTextColor(50, 50, 50);

      // Assinatura 1: O Professor / Responsável
      doc.setDrawColor(150, 150, 150);
      doc.line(marginX + 10, sigY, marginX + sigWidth - 10, sigY);
      doc.text('O Professor / Técnico', marginX + (sigWidth / 2), sigY + 4, { align: 'center' });

      // Assinatura 2: O Director de Turma / Pedagógico
      doc.line(marginX + sigWidth + 10, sigY, marginX + (sigWidth * 2) - 10, sigY);
      doc.text('O Director de Turma / DAE', marginX + sigWidth + (sigWidth / 2), sigY + 4, { align: 'center' });

      // Assinatura 3: O Director da Escola
      doc.line(marginX + (sigWidth * 2) + 10, sigY, marginX + (sigWidth * 3) - 10, sigY);
      doc.text('O Director da Instituição', marginX + (sigWidth * 2) + (sigWidth / 2), sigY + 4, { align: 'center' });
    }

    const safeNome = nomeFicheiro.toLowerCase().endsWith('.pdf') ? nomeFicheiro : `${nomeFicheiro}.pdf`;
    doc.save(safeNome);
    return true;
  }

  // =========================================================================
  // 2. EXCEL — gerado no SERVIDOR (openpyxl): ficheiro sempre válido, com o nome real da escola,
  //    logótipo/emblema configurado e hora de emissão com segundos. (O motor do navegador gravava
  //    ~16 000 colunas e 1 000 linhas ocultas e alguns leitores de Excel diziam «ficheiro corrompido».)
  // =========================================================================
  async function exportarExcel({
    titulo = 'Relatório Oficial SIGEIMA',
    subtitulo = '',
    cabecalhos = [],
    linhas = [],
    orientacao = 'landscape',
    nomeFicheiro = 'Relatorio.xlsx'
  }) {
    if (typeof window.sigeGerarExcelServidor !== 'function') {
      throw new Error('Não foi possível gerar o ficheiro Excel neste momento. Recarregue a página e tente de novo.');
    }
    const blob = await window.sigeGerarExcelServidor({ titulo, subtitulo, cabecalhos, linhas, orientacao, nomeFicheiro });
    const safeNome = nomeFicheiro.toLowerCase().endsWith('.xlsx') ? nomeFicheiro : `${nomeFicheiro}.xlsx`;
    await descarregarBlob(blob, safeNome);
    return true;
  }
  // =========================================================================
  // 3. MOTOR WORD (DOCX) COM docx.js (docx)
  // =========================================================================
  async function exportarWord({
    titulo = 'Documento Oficial',
    subtitulo = '',
    cabecalhos = [],
    linhas = [],
    orientacao = 'portrait',
    nomeFicheiro = 'Documento.docx',
    metadadosExtras = {}
  }) {
    await carregarLib('word');
    const docxLib = window.docx;
    if (!docxLib) {
      console.error('[SigeExport] docx.js não está disponível globalmente.');
      throw new Error('A biblioteca docx.js não foi carregada.');
    }

    const {
      Document,
      Packer,
      Paragraph,
      TextRun,
      Table,
      TableRow,
      TableCell,
      WidthType,
      AlignmentType,
      BorderStyle,
      PageOrientation
    } = docxLib;

    const meta = obterMetadadosInstituicao();
    const logo = await obterLogoDocumento();
    const isLandscape = orientacao === 'landscape';

    // Montar Cabeçalho do Word
    const elementosCorpo = [];
    if (logo && docxLib.ImageRun) {
      try {
        elementosCorpo.push(new Paragraph({
          alignment: AlignmentType.CENTER,
          spacing: { after: 60 },
          children: [new docxLib.ImageRun({ type: logo.tipo, data: logo.bytes, transformation: { width: 52, height: 52 } })]
        }));
      } catch (_) { /* sem logótipo se a imagem não for aceite */ }
    }
    elementosCorpo.push(
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { line: 360, after: 60 },
        children: [
          new TextRun({
            text: meta.pais,
            bold: true,
            size: 24, // 10pt
            font: 'Times New Roman'
          })
        ]
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { line: 360, after: 60 },
        children: [
          new TextRun({
            text: meta.ministerio,
            size: 24, // 8pt
            color: '64748B',
            font: 'Times New Roman'
          })
        ]
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { line: 360, after: 120 },
        children: [
          new TextRun({
            text: meta.escola,
            bold: true,
            size: 24, // 11pt
            color: '1E3A8A',
            font: 'Times New Roman'
          })
        ]
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { line: 360, after: 200 },
        border: {
          bottom: { style: BorderStyle.SINGLE, size: 8, color: '1E3A8A', space: 4 }
        },
        children: meta.localidade ? [
          new TextRun({
            text: meta.localidade,
            size: 24,
            color: '94A3B8',
            italics: true,
            font: 'Times New Roman'
          })
        ] : []
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { line: 360, before: 100, after: 80 },
        children: [
          new TextRun({
            text: titulo.toUpperCase(),
            bold: true,
            size: 24, // 12pt
            color: '0F172A',
            font: 'Times New Roman'
          })
        ]
      })
    );

    if (subtitulo) {
      elementosCorpo.push(
        new Paragraph({
          alignment: AlignmentType.CENTER,
          spacing: { line: 360, after: 160 },
          children: [
            new TextRun({
              text: subtitulo,
              size: 24,
              color: '475569',
              font: 'Times New Roman'
            })
          ]
        })
      );
    }

    // Metadados adicionais em caixa informativa
    const metaEntries = Object.entries(metadadosExtras);
    if (metaEntries.length > 0) {
      const metaCells = metaEntries.map(([k, v]) => {
        return new TableCell({
          shading: { fill: 'F8FAFC' },
          borders: {
            top: { style: BorderStyle.SINGLE, size: 4, color: 'CBD5E1' },
            bottom: { style: BorderStyle.SINGLE, size: 4, color: 'CBD5E1' },
            left: { style: BorderStyle.SINGLE, size: 4, color: 'CBD5E1' },
            right: { style: BorderStyle.SINGLE, size: 4, color: 'CBD5E1' }
          },
          children: [
            new Paragraph({
              alignment: AlignmentType.CENTER,
              children: [
                new TextRun({ text: `${k}: `, bold: true, size: 16, font: 'Times New Roman' }),
                new TextRun({ text: String(v || '-'), size: 24, font: 'Times New Roman' })
              ]
            })
          ]
        });
      });

      elementosCorpo.push(
        new Table({
          width: { size: 100, type: WidthType.PERCENTAGE },
          rows: [new TableRow({ children: metaCells })]
        })
      );

      elementosCorpo.push(new Paragraph({ spacing: { line: 360, after: 160 } }));
    }

    // Montar Tabela Principal
    if (cabecalhos.length > 0 && linhas.length > 0) {
      const larguraTotal = isLandscape ? 15400 : 10400; // DXA (A4 com margens de 0,5 pol.)
      const colWidthPercent = Math.floor(larguraTotal / cabecalhos.length);

      const tableRows = [
        new TableRow({
          tableHeader: true,
          children: cabecalhos.map(h => new TableCell({
            width: { size: colWidthPercent, type: WidthType.DXA },
            shading: { fill: '1E3A8A' },
            margins: { top: 100, bottom: 100, left: 80, right: 80 },
            borders: {
              top: { style: BorderStyle.SINGLE, size: 4, color: 'CBD5E1' },
              bottom: { style: BorderStyle.SINGLE, size: 6, color: '1E3A8A' },
              left: { style: BorderStyle.SINGLE, size: 4, color: 'CBD5E1' },
              right: { style: BorderStyle.SINGLE, size: 4, color: 'CBD5E1' }
            },
            children: [
              new Paragraph({
                alignment: AlignmentType.CENTER,
                spacing: { line: 360 },
                children: [
                  new TextRun({
                    text: h,
                    bold: true,
                    size: 24,
                    color: 'FFFFFF',
                    font: 'Times New Roman'
                  })
                ]
              })
            ]
          }))
        })
      ];

      linhas.forEach((linhaDados, idx) => {
        const isAlt = idx % 2 === 1;
        tableRows.push(
          new TableRow({
            children: cabecalhos.map((_, colIdx) => {
              const val = limparTextoXml(linhaDados[colIdx]);
              const numVal = parseFloat(String(val).replace(',', '.'));
              const isNeg = (!isNaN(numVal) && numVal >= 0 && numVal < 9.5);
              return new TableCell({
                width: { size: colWidthPercent, type: WidthType.DXA },
                shading: { fill: isAlt ? 'F8FAFC' : 'FFFFFF' },
                margins: { top: 60, bottom: 60, left: 60, right: 60 },
                borders: {
                  top: { style: BorderStyle.SINGLE, size: 4, color: 'E2E8F0' },
                  bottom: { style: BorderStyle.SINGLE, size: 4, color: 'E2E8F0' },
                  left: { style: BorderStyle.SINGLE, size: 4, color: 'E2E8F0' },
                  right: { style: BorderStyle.SINGLE, size: 4, color: 'E2E8F0' }
                },
                children: [
                  new Paragraph({
                    alignment: colIdx <= 2 ? AlignmentType.LEFT : AlignmentType.CENTER,
                    spacing: { line: 360 },
                    children: [
                      new TextRun({
                        text: String(val || '-'),
                        size: 24,
                        font: 'Times New Roman',
                        bold: isNeg,
                        color: isNeg ? 'DC2626' : '1E293B'
                      })
                    ]
                  })
                ]
              });
            })
          })
        );
      });

      elementosCorpo.push(
        new Table({
          width: { size: larguraTotal, type: WidthType.DXA },
          columnWidths: cabecalhos.map(() => colWidthPercent),
          rows: tableRows
        })
      );
    }

    // Assinaturas Oficiais
    elementosCorpo.push(new Paragraph({ spacing: { line: 360, before: 300, after: 100 } }));
    const assinaturasTable = new Table({
      width: { size: 100, type: WidthType.PERCENTAGE },
      rows: [
        new TableRow({
          children: [
            new TableCell({
              borders: {
                top: { style: BorderStyle.NONE },
                bottom: { style: BorderStyle.NONE },
                left: { style: BorderStyle.NONE },
                right: { style: BorderStyle.NONE }
              },
              children: [
                new Paragraph({
                  alignment: AlignmentType.CENTER,
                  border: { top: { style: BorderStyle.SINGLE, size: 4, color: '94A3B8' } },
                  children: [new TextRun({ text: 'O Professor / Técnico', size: 24, font: 'Times New Roman' })]
                })
              ]
            }),
            new TableCell({
              borders: {
                top: { style: BorderStyle.NONE },
                bottom: { style: BorderStyle.NONE },
                left: { style: BorderStyle.NONE },
                right: { style: BorderStyle.NONE }
              },
              children: [
                new Paragraph({
                  alignment: AlignmentType.CENTER,
                  border: { top: { style: BorderStyle.SINGLE, size: 4, color: '94A3B8' } },
                  children: [new TextRun({ text: 'O Director de Turma / DAE', size: 24, font: 'Times New Roman' })]
                })
              ]
            }),
            new TableCell({
              borders: {
                top: { style: BorderStyle.NONE },
                bottom: { style: BorderStyle.NONE },
                left: { style: BorderStyle.NONE },
                right: { style: BorderStyle.NONE }
              },
              children: [
                new Paragraph({
                  alignment: AlignmentType.CENTER,
                  border: { top: { style: BorderStyle.SINGLE, size: 4, color: '94A3B8' } },
                  children: [new TextRun({ text: 'O Director da Instituição', size: 24, font: 'Times New Roman' })]
                })
              ]
            })
          ]
        })
      ]
    });
    elementosCorpo.push(assinaturasTable);
    elementosCorpo.push(new Paragraph({
      alignment: AlignmentType.LEFT,
      spacing: { line: 360, before: 240 },
      children: [new TextRun({
        text: `Documento processado por computador em ${formatarDataHoraEmissao()}`,
        italics: true, size: 24, color: '64748B', font: 'Times New Roman'
      })]
    }));

    const doc = new Document({
      sections: [{
        properties: {
          page: {
            orientation: isLandscape ? PageOrientation.LANDSCAPE : PageOrientation.PORTRAIT,
            margin: {
              top: 720,    // 0.5 inch
              right: 720,
              bottom: 720,
              left: 720
            }
          }
        },
        children: elementosCorpo
      }]
    });

    let blob;
    try {
      blob = await Packer.toBlob(doc);
    } catch (_) {
      const b64 = await Packer.toBase64String(doc);
      const byteChars = atob(b64);
      const byteNumbers = new Array(byteChars.length);
      for (let i = 0; i < byteChars.length; i++) {
        byteNumbers[i] = byteChars.charCodeAt(i);
      }
      const byteArray = new Uint8Array(byteNumbers);
      blob = new Blob([byteArray], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' });
    }

    const safeNome = nomeFicheiro.toLowerCase().endsWith('.docx') ? nomeFicheiro : `${nomeFicheiro}.docx`;
    descarregarBlob(blob, safeNome);
    return true;
  }

  // =========================================================================
  // EXPORTAÇÃO UNIVERSAL A PARTIR DE TABELA OU ELEMENTO HTML
  // =========================================================================
  async function exportarTabelaHtml(tabelaOuId, formato, opcoes = {}) {
    const dados = extrairDadosTabela(tabelaOuId, opcoes);
    if (!dados || dados.linhas.length === 0) {
      alert('Não existem dados carregados nesta tabela para exportar.');
      return false;
    }

    const config = {
      titulo: opcoes.titulo || 'Relatório Oficial SIGEIMA',
      subtitulo: opcoes.subtitulo || '',
      cabecalhos: dados.cabecalhos,
      linhas: dados.linhas,
      orientacao: opcoes.orientacao || (dados.cabecalhos.length > 7 ? 'landscape' : 'portrait'),
      nomeFicheiro: opcoes.nomeFicheiro || `Relatorio_${new Date().toISOString().slice(0, 10)}`,
      metadadosExtras: opcoes.metadadosExtras || {},
      totais: Array.isArray(opcoes.totais) ? opcoes.totais : []
    };

    const fmt = String(formato).toLowerCase();
    // Excel e Word não têm o bloco de resumo do PDF: os totais seguem como linhas no fim da tabela
    if (fmt !== 'pdf' && config.totais.length > 0 && config.cabecalhos.length > 0) {
      const n = config.cabecalhos.length;
      config.linhas = config.linhas.concat(config.totais.map(t => {
        const l = new Array(n).fill('');
        l[0] = t.rotulo;
        l[n - 1] = t.valor;
        return l;
      }));
    }
    if (fmt === 'pdf') {
      return await exportarPdf(config);
    } else if (fmt === 'excel' || fmt === 'xlsx') {
      return await exportarExcel(config);
    } else if (fmt === 'word' || fmt === 'docx') {
      return await exportarWord(config);
    } else {
      console.warn('[SigeExport] Formato não reconhecido:', formato);
    }
  }

  // Retornar API pública do módulo
  return {
    exportarPdf,
    exportarExcel,
    exportarWord,
    exportarTabelaHtml,
    extrairDadosTabela,
    obterMetadadosInstituicao,
    descarregarBlob
  };
}));
