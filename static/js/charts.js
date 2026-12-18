// Small pieces the History and Insights screens share: a stat tile, a length
// of time in words, and two charts drawn as inline SVG. There is no chart
// library, so a chart is a handful of rects with a <title> each for its tooltip.
// Colors come from style.css (.chart-*), so every theme, light or dark, reads.
const Charts = {
  NS: "http://www.w3.org/2000/svg",

  svg( tag , attrs , children ) {
    const node = document.createElementNS( this.NS , tag );
    Object.entries( attrs || {} ).forEach( ( entry ) => node.setAttribute( entry[ 0 ] , String( entry[ 1 ] ) ) );
    ( children || [] ).forEach( ( child ) => node.appendChild( child ) );
    return node;
  },

  // A shape with a tooltip, which is the <title> a browser shows on hover.
  shape( tag , attrs , tip ) {
    const node = this.svg( tag , attrs );
    if ( tip ) {
      const title = this.svg( "title" );
      title.textContent = tip;
      node.appendChild( title );
    }
    return node;
  },

  text( words , attrs ) {
    const node = this.svg( "text" , { class: "chart-text" , ...attrs } );
    node.textContent = words;
    return node;
  },

  // 4500 seconds is "1 h 15 min"; nothing is a dash.
  duration( seconds ) {
    if ( !( seconds > 0 ) ) return "–";
    if ( seconds < 30 ) return I18n.get( "history.under_minute" );
    return Videos.total( seconds );
  },

  // "2026-12-31" in the reader's own format.
  date( day ) {
    const [ year , month , date ] = day.split( "-" ).map( Number );
    return new Date( year , month - 1 , date ).toLocaleDateString( [] , { dateStyle: "medium" } );
  },

  // "2026-12" as "Dec 2026".
  month( month ) {
    const [ year , number ] = month.split( "-" ).map( Number );
    return new Date( year , number - 1 , 1 ).toLocaleDateString( [] , { month: "short" , year: "numeric" } );
  },

  // A figure with its name over it. look sizes the column it sits in.
  tile( label , value , sub , look ) {
    return Dom.el( "div" , { class: look || "col-6 col-md-4 col-xl-3" , children: [
      Dom.el( "div" , { class: "card h-100" , children: [
        Dom.el( "div" , { class: "card-body py-2" , children: [
          Dom.el( "div" , { class: "small text-body-secondary" , text: label } ),
          Dom.el( "div" , { class: "fs-5 fw-semibold" , children: value instanceof Node ? [ value ] : undefined , text: value instanceof Node ? undefined : value } ),
          ...( sub ? [ Dom.el( "div" , { class: "small text-body-secondary" , text: sub } ) ] : [] ),
        ] } ),
      ] } ),
    ] } );
  },

  // The top of the scale: 2, 4 or 10 times a power of ten, so its half is whole.
  niceMax( value ) {
    const power = Math.pow( 10 , Math.floor( Math.log10( Math.max( value , 1 ) ) ) );
    const part = value / power;
    return ( part <= 1 ? 2 : part <= 2 ? 2 : part <= 4 ? 4 : 10 ) * power;
  },

  // Plays per month, as bars. months is [{ month , plays , seconds }].
  monthBars( months ) {
    const [ width , height , left , right , top , bottom ] = [ 480 , 180 , 36 , 6 , 8 , 22 ];
    const plotW = width - left - right;
    const plotH = height - top - bottom;
    const high = this.niceMax( Math.max( ...months.map( ( each ) => each.plays ) , 1 ) );
    const step = plotW / months.length;
    const barW = Math.max( 1 , step * 0.7 );
    const svg = this.svg( "svg" , {
      class: "chart" , viewBox: "0 0 " + width + " " + height , role: "img" , preserveAspectRatio: "xMidYMid meet" ,
      "aria-label": I18n.get( "history.chart_months_label" ).replace( "{first}" , this.month( months[ 0 ].month ) ).replace( "{last}" , this.month( months[ months.length - 1 ].month ) ) ,
    } );
    [ 0 , high / 2 , high ].forEach( ( tick ) => {
      const y = top + plotH - plotH * tick / high;
      svg.append( this.svg( "line" , { class: "chart-grid" , x1: left , x2: width - right , y1: y , y2: y } ) );
      svg.append( this.text( tick.toLocaleString() , { x: left - 4 , y: y + 4 , "text-anchor": "end" } ) );
    } );
    months.forEach( ( each , index ) => {
      const x = left + index * step;
      const barH = plotH * each.plays / high;
      svg.append( this.svg( "rect" , { class: "chart-bar" , x: x + ( step - barW ) / 2 , y: top + plotH - barH , width: barW , height: barH , "pointer-events": "none" } ) );
      // The whole column answers the pointer, so an empty month has a tooltip too.
      const tip = I18n.get( "history.chart_tip" ).replace( "{month}" , this.month( each.month ) ).replace( "{plays}" , each.plays.toLocaleString() ).replace( "{time}" , this.duration( each.seconds ) );
      svg.append( this.shape( "rect" , { x: x , y: top , width: step , height: plotH , fill: "transparent" } , tip ) );
    } );
    // Up to six month names along the foot, the first and last at the edges.
    const labels = Math.min( months.length , 6 );
    for ( let index = 0; index < labels; index += 1 ) {
      const at = labels === 1 ? 0 : Math.round( index * ( months.length - 1 ) / ( labels - 1 ) );
      const first = labels > 1 && index === 0;
      const last = labels > 1 && index === labels - 1;
      svg.append( this.text( this.month( months[ at ].month ) , {
        x: first ? left : last ? width - right : left + ( at + 0.5 ) * step , y: height - 6 ,
        "text-anchor": first ? "start" : last ? "end" : "middle" ,
      } ) );
    }
    return svg;
  },

  // Plays by weekday (Monday first) and hour. hours is 7 rows of 24 counts.
  heatmap( hours ) {
    const [ width , left , top , cellH ] = [ 480 , 34 , 14 , 17 ];
    const cellW = ( width - left - 2 ) / 24;
    const height = top + 7 * cellH + 2;
    const high = Math.max( ...hours.map( ( row ) => Math.max( ...row ) ) , 1 );
    const svg = this.svg( "svg" , {
      class: "chart" , viewBox: "0 0 " + width + " " + height , role: "img" , preserveAspectRatio: "xMidYMid meet" ,
      "aria-label": I18n.get( "insights.heat_label" ) ,
    } );
    // 1 January 2024 was a Monday.
    const day = ( row , style ) => new Date( 2024 , 0 , 1 + row ).toLocaleDateString( [] , { weekday: style } );
    const hour = ( at ) => new Date( 2024 , 0 , 1 , at ).toLocaleTimeString( [] , { hour: "numeric" } );
    for ( let row = 0; row < 7; row += 1 ) {
      svg.append( this.text( day( row , "short" ) , { x: left - 4 , y: top + row * cellH + cellH * 0.7 , "text-anchor": "end" } ) );
      for ( let at = 0; at < 24; at += 1 ) {
        const plays = hours[ row ][ at ];
        const words = I18n.get( "insights.heat_tip" ).replace( "{day}" , day( row , "long" ) ).replace( "{hour}" , hour( at ) ).replace( "{plays}" , plays.toLocaleString() );
        svg.append( this.shape( "rect" , {
          class: "chart-cell" , x: left + at * cellW + 0.75 , y: top + row * cellH + 0.75 , width: cellW - 1.5 , height: cellH - 1.5 , rx: 2 ,
          "fill-opacity": plays === 0 ? 0.06 : 0.2 + 0.8 * plays / high ,
        } , words ) );
      }
    }
    for ( let at = 0; at < 24; at += 3 ) {
      svg.append( this.text( hour( at ) , { x: left + at * cellW + 1 , y: 9 , "text-anchor": "start" } ) );
    }
    return svg;
  },
};
